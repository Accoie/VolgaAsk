import hashlib
from datetime import date
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import event, select
from sqlalchemy.exc import DBAPIError

import indexer as indexer_module
from consumer import ProcessingCommand
from database.models import Chunk, Document, DocumentAmendment
from pipeline import DocumentError, DocumentFailure, process_pdf
from storage import original_path

PDF = b"%PDF-1.7\nSynthetic integration fixture"
CHECKSUM = hashlib.sha256(PDF).hexdigest()


def test_command_requires_supported_type_and_ids():
    # Act & Assert
    with pytest.raises(ValidationError):
        ProcessingCommand.model_validate_json(b'{"message_type":"other","message_id":"bad","document_id":"bad"}')


def test_indexing_command_requires_file_path():
    # Act & Assert
    with pytest.raises(ValidationError, match="путь к PDF"):
        ProcessingCommand(message_id=uuid4(), message_type="index_document", document_id=uuid4())


def test_pipeline_rejects_non_pdf(tmp_path):
    # Arrange
    pdf = tmp_path / "not-a-pdf.pdf"
    pdf.write_bytes(b"Not a PDF")

    # Act
    with pytest.raises(DocumentFailure, match="invalid_pdf") as failure:
        process_pdf(pdf)

    # Assert
    assert failure.value.code is DocumentError.INVALID_PDF


def test_publish_is_idempotent_and_preserves_employee_metadata(indexer, monkeypatch):
    # Arrange
    command = register_pdf(indexer)
    base_id = uuid4()
    with indexer.sessions.begin() as session:
        session.add(Document(id=base_id, title="Base", filename="base.pdf", checksum=str(base_id), status="ready"))
        session.flush()
        session.add(DocumentAmendment(document_id=command.document_id, target_document_id=base_id))
    pipeline = Mock(return_value=([fixture_chunk()], False))
    monkeypatch.setattr(indexer_module, "process_pdf", pipeline)

    # Act
    indexer.process_command(command)
    indexer.process_command(command)

    # Assert
    pdf = original_path(command.document_id)
    pipeline.assert_called_once_with(pdf)
    assert pdf.read_bytes() == PDF
    with indexer.sessions() as session:
        assert session.get(Document, command.document_id).status == "ready"
        chunk = session.scalars(select(Chunk)).one()
        assert chunk.document_date == "2024-05-06"
        assert chunk.amendant


def test_failed_commit_redelivers_from_preserved_original(initialized_database, indexer, monkeypatch):
    # Arrange
    engine, _ = initialized_database
    command = register_pdf(indexer)
    monkeypatch.setattr(indexer_module, "process_pdf", Mock(return_value=([fixture_chunk()], False)))
    commits = 0

    def interrupt_publish(connection):
        nonlocal commits
        commits += 1
        if commits == 2:
            connection.exec_driver_sql("SELECT 1 / 0")

    event.listen(engine, "commit", interrupt_publish)

    # Act & Assert
    try:
        with pytest.raises(DBAPIError, match="division by zero"):
            indexer.process_command(command)
    finally:
        event.remove(engine, "commit", interrupt_publish)
    with indexer.sessions() as session:
        assert session.get(Document, command.document_id).status == "indexing"
        assert session.scalar(select(Chunk.id)) is None
    assert original_path(command.document_id).read_bytes() == PDF

    # Act
    indexer.process_command(command)

    # Assert
    with indexer.sessions() as session:
        assert session.get(Document, command.document_id).status == "ready"
        assert session.scalars(select(Chunk)).one().document_date == "2024-05-06"


def test_repeated_deletion_retries_file_cleanup_after_database_commit(indexer, monkeypatch):
    # Arrange
    command = register_pdf(indexer)
    document_id = command.document_id
    monkeypatch.setattr(indexer_module, "process_pdf", Mock(return_value=([fixture_chunk()], False)))
    indexer.process_command(command)
    base_id = uuid4()
    with indexer.sessions.begin() as session:
        session.add(Document(id=base_id, title="Base", filename="base.pdf", checksum=str(base_id), status="ready"))
        session.flush()
        session.add(DocumentAmendment(document_id=document_id, target_document_id=base_id))
        session.get(Document, document_id).status = "deleting"

    # Act & Assert
    indexer.process_command(command)
    with monkeypatch.context() as broken_files:
        broken_files.setattr(Path, "unlink", Mock(side_effect=OSError("Temporary storage outage")))
        with pytest.raises(OSError, match="storage outage"):
            indexer.delete_document(document_id)
    with indexer.sessions() as session:
        assert session.get(Document, document_id) is None
        assert session.scalar(select(Chunk.id)) is None
        assert session.scalar(select(DocumentAmendment.document_id)) is None
    assert original_path(document_id).is_file()

    # Act
    indexer.delete_document(document_id)
    indexer.process_command(command)

    # Assert
    assert not original_path(document_id).exists()


def test_indexing_cannot_restore_document_marked_for_deletion_during_processing(indexer, monkeypatch):
    # Arrange
    command = register_pdf(indexer)

    def mark_deleting_during_pipeline(path):
        with indexer.sessions.begin() as session:
            session.get(Document, command.document_id).status = "deleting"
        return [fixture_chunk()], False

    monkeypatch.setattr(indexer_module, "process_pdf", mark_deleting_during_pipeline)

    # Act
    indexer.process_command(command)

    # Assert
    with indexer.sessions() as session:
        assert session.get(Document, command.document_id).status == "deleting"
        assert session.scalar(select(Chunk.id)) is None
    assert original_path(command.document_id).is_file()


def test_pipeline_error_is_persisted_and_duplicate_delivery_does_not_retry_it(indexer, monkeypatch):
    # Arrange
    command = register_pdf(indexer)
    pipeline = Mock(side_effect=DocumentFailure(DocumentError.CHECKER_UNAVAILABLE))
    monkeypatch.setattr(indexer_module, "process_pdf", pipeline)

    # Act
    indexer.process_command(command)
    indexer.process_command(command)

    # Assert
    pipeline.assert_called_once_with(original_path(command.document_id))
    with indexer.sessions() as session:
        document = session.get(Document, command.document_id)
        assert (document.status, document.error_code) == ("failed", "checker_unavailable")
    assert original_path(command.document_id).read_bytes() == PDF


@pytest.mark.parametrize("file_path", ["../outside.pdf", "/absolute.pdf", f"raw/{uuid4()}.pdf"])
def test_worker_rejects_paths_outside_the_documents_original(indexer, monkeypatch, file_path):
    # Arrange
    command = register_pdf(indexer)
    command.file_path = file_path
    pipeline = Mock()
    monkeypatch.setattr(indexer_module, "process_pdf", pipeline)

    # Act
    indexer.process_command(command)

    # Assert
    pipeline.assert_not_called()
    with indexer.sessions() as session:
        assert session.get(Document, command.document_id).status == "failed"


def register_pdf(indexer):
    document_id = uuid4()
    with indexer.sessions.begin() as session:
        session.add(Document(id=document_id, title="Test", filename="test.pdf", checksum=CHECKSUM,
                             document_date=date(2024, 5, 6), status="queued"))
    original_path(document_id).write_bytes(PDF)
    return ProcessingCommand(message_id=uuid4(), message_type="index_document", document_id=document_id,
                             file_path=f"raw/{document_id}.pdf")


def fixture_chunk():
    return {"text": "Сведения о документе", "chunk_index": 0, "headings": [], "embedding": [1.0] * 768}
