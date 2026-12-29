"""Транзакции индексации, восстановление после сбоев и удаление оригиналов."""

import hashlib
from datetime import date
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID, uuid4

import indexer as indexer_module
import pytest
from database.models import Chunk, Document, DocumentAmendment, DocumentUpdate, OutboxMessage
from pipeline import DocumentError, DocumentProcessingError
from sqlalchemy import event, select
from sqlalchemy.exc import DBAPIError
from storage import original_pdf_path

PDF = b"%PDF-1.7\nSynthetic integration fixture"
CHECKSUM = hashlib.sha256(PDF).hexdigest()


def test_publish_is_idempotent_and_preserves_employee_metadata(indexer, monkeypatch):
    # Arrange
    document_id, file_path = register_pdf(indexer)
    base_id = uuid4()
    with indexer.sessions.begin() as session:
        session.add(Document(id=base_id, title="Base", filename="base.pdf", checksum=str(base_id), status="ready"))
        session.flush()
        session.add(DocumentAmendment(document_id=document_id, target_document_id=base_id))
    pipeline = Mock(return_value=([fixture_chunk()], False))
    monkeypatch.setattr(indexer_module, "process_pdf", pipeline)

    # Act
    indexer.index_document(document_id, file_path)
    indexer.index_document(document_id, file_path)

    # Assert
    pdf = original_pdf_path(document_id)
    pipeline.assert_called_once_with(pdf)
    assert pdf.read_bytes() == PDF
    with indexer.sessions() as session:
        assert session.get(Document, document_id).status == "ready"
        chunk = session.scalars(select(Chunk)).one()
        assert chunk.document_date == "2024-05-06"
        assert chunk.amendant


def test_failed_commit_redelivers_from_preserved_original(initialized_database, indexer, monkeypatch):
    # Arrange
    engine, _ = initialized_database
    document_id, file_path = register_pdf(indexer)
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
        with pytest.raises(DBAPIError) as failure:
            indexer.index_document(document_id, file_path)
        assert getattr(failure.value.orig, "sqlstate", None) == "22012"  # division_by_zero
    finally:
        event.remove(engine, "commit", interrupt_publish)
    with indexer.sessions() as session:
        assert session.get(Document, document_id).status == "indexing"
        assert session.scalar(select(Chunk.id)) is None
    assert original_pdf_path(document_id).read_bytes() == PDF

    # Act
    indexer.index_document(document_id, file_path)

    # Assert
    with indexer.sessions() as session:
        assert session.get(Document, document_id).status == "ready"
        assert session.scalars(select(Chunk)).one().document_date == "2024-05-06"


def test_repeated_deletion_retries_file_cleanup_after_database_commit(indexer, monkeypatch):
    # Arrange
    document_id, file_path = register_pdf(indexer)
    monkeypatch.setattr(indexer_module, "process_pdf", Mock(return_value=([fixture_chunk()], False)))
    indexer.index_document(document_id, file_path)
    base_id = uuid4()
    with indexer.sessions.begin() as session:
        session.add(Document(id=base_id, title="Base", filename="base.pdf", checksum=str(base_id), status="ready"))
        session.flush()
        session.add(DocumentAmendment(document_id=document_id, target_document_id=base_id))
        session.get(Document, document_id).status = "deleting"

    # Act & Assert
    indexer.index_document(document_id, file_path)
    with monkeypatch.context() as broken_files:
        broken_files.setattr(Path, "unlink", Mock(side_effect=OSError("Temporary storage outage")))
        with pytest.raises(OSError, match="storage outage"):
            indexer.delete_document(document_id)
    with indexer.sessions() as session:
        assert session.get(Document, document_id) is None
        assert session.scalar(select(Chunk.id)) is None
        assert session.scalar(select(DocumentAmendment.document_id)) is None
    assert original_pdf_path(document_id).is_file()

    # Act
    indexer.delete_document(document_id)
    indexer.index_document(document_id, file_path)

    # Assert
    assert not original_pdf_path(document_id).exists()


def test_indexing_cannot_restore_document_marked_for_deletion_during_processing(indexer, monkeypatch):
    # Arrange
    document_id, file_path = register_pdf(indexer)

    def mark_deleting_during_pipeline(path):
        with indexer.sessions.begin() as session:
            session.get(Document, document_id).status = "deleting"
        return [fixture_chunk()], False

    monkeypatch.setattr(indexer_module, "process_pdf", mark_deleting_during_pipeline)

    # Act
    indexer.index_document(document_id, file_path)

    # Assert
    with indexer.sessions() as session:
        assert session.get(Document, document_id).status == "deleting"
        assert session.scalar(select(Chunk.id)) is None
    assert original_pdf_path(document_id).is_file()


def test_pipeline_error_is_persisted_and_duplicate_delivery_does_not_retry_it(indexer, monkeypatch):
    # Arrange
    document_id, file_path = register_pdf(indexer)
    pipeline = Mock(side_effect=DocumentProcessingError(DocumentError.UNREADABLE_TEXT))
    monkeypatch.setattr(indexer_module, "process_pdf", pipeline)

    # Act
    indexer.index_document(document_id, file_path)
    indexer.index_document(document_id, file_path)

    # Assert
    pipeline.assert_called_once_with(original_pdf_path(document_id))
    with indexer.sessions() as session:
        document = session.get(Document, document_id)
        assert (document.status, document.error_code) == ("failed", "unreadable_text")
    assert original_pdf_path(document_id).read_bytes() == PDF


@pytest.mark.parametrize("file_path", ["../outside.pdf", "/absolute.pdf", f"raw/{uuid4()}.pdf"])
def test_indexer_rejects_paths_outside_the_documents_original(indexer, monkeypatch, file_path):
    # Arrange
    document_id, _ = register_pdf(indexer)
    pipeline = Mock()
    monkeypatch.setattr(indexer_module, "process_pdf", pipeline)

    # Act
    indexer.index_document(document_id, file_path)

    # Assert
    pipeline.assert_not_called()
    with indexer.sessions() as session:
        assert session.get(Document, document_id).status == "failed"


def register_pdf(indexer: indexer_module.DocumentIndexer) -> tuple[UUID, str]:
    document_id = uuid4()
    with indexer.sessions.begin() as session:
        session.add(
            Document(
                id=document_id,
                title="Test",
                filename="test.pdf",
                checksum=CHECKSUM,
                document_date=date(2024, 5, 6),
                status="queued",
            )
        )
    original_pdf_path(document_id).write_bytes(PDF)
    return document_id, f"raw/{document_id}.pdf"


def fixture_chunk():
    return {"text": "Сведения о документе", "chunk_index": 0, "headings": [], "embedding": [1.0] * 768}


def test_temporary_checker_failure_can_recover_before_final_attempt(indexer, monkeypatch):
    document_id, file_path = register_pdf(indexer)
    pipeline = Mock(side_effect=[DocumentProcessingError(DocumentError.CHECKER_TIMEOUT), ([fixture_chunk()], False)])
    monkeypatch.setattr(indexer_module, "process_pdf", pipeline)

    with pytest.raises(DocumentProcessingError):
        indexer.index_document(document_id, file_path)
    indexer.index_document(document_id, file_path)
    indexer.mark_failed(document_id, DocumentError.INDEX_FAILED)

    with indexer.sessions() as session:
        assert session.get(Document, document_id).status == "ready"
        assert session.scalar(select(Chunk.id)) is not None


def test_permanent_storage_failure_marks_unfinished_document_as_failed(indexer):
    document_id, _ = register_pdf(indexer)
    indexer.mark_failed(document_id, DocumentError.INDEX_FAILED)
    with indexer.sessions() as session:
        document = session.get(Document, document_id)
        assert (document.status, document.error_code) == ("failed", "index_failed")
    assert original_pdf_path(document_id).is_file()


def test_manual_upload_is_indexed_and_deleted(indexer, tmp_path, monkeypatch):
    document_id, _ = register_pdf(indexer)
    upload = tmp_path / "uploads" / f"{document_id}.pdf"
    upload.parent.mkdir()
    original_pdf_path(document_id).rename(upload)
    pipeline = Mock(return_value=([fixture_chunk()], False))
    monkeypatch.setattr(indexer_module, "process_pdf", pipeline)

    indexer.index_document(document_id, None)
    pipeline.assert_called_once_with(upload)
    with indexer.sessions.begin() as session:
        session.get(Document, document_id).status = "deleting"
    indexer.delete_document(document_id)
    assert not upload.exists()


@pytest.mark.parametrize("fails", [True, False])
def test_manual_update_preserves_original_until_publish(indexer, monkeypatch, fails):
    candidate, path = register_pdf(indexer)
    old, target, amendment = uuid4(), uuid4(), uuid4()
    with indexer.sessions.begin() as db:
        for key in (old, target, amendment):
            db.add(Document(id=key, title="Original", filename="old.pdf", checksum=str(key), status="ready"))
        db.flush()
        db.add(DocumentUpdate(document_id=candidate, previous_id=old))
        db.add(DocumentAmendment(document_id=old, target_document_id=target))
        db.add(DocumentAmendment(document_id=amendment, target_document_id=old))
        db.add(Chunk(document_id=str(old), **fixture_chunk()))

    def process(_):
        with indexer.sessions() as db:
            assert db.get(Document, old).status == "ready"
        if fails:
            raise ValueError("Invalid PDF")
        return [fixture_chunk()], False

    monkeypatch.setattr(indexer_module, "process_pdf", process)
    indexer.index_document(candidate, path)
    published = old if fails else candidate
    with indexer.sessions() as db:
        assert db.get(DocumentUpdate, candidate) is None
        assert db.get(Document, published).status == "ready"
        assert db.get(DocumentAmendment, (published, target))
        assert db.get(DocumentAmendment, (amendment, published))
        assert db.scalars(select(Chunk.document_id)).one() == str(published)
        cleanup = db.scalar(select(OutboxMessage))
        if fails:
            assert cleanup is None
        else:
            assert db.get(Document, old) is None
            assert cleanup.message_type == "delete_document" and cleanup.document_id == old
