import hashlib
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, Mock, call
from uuid import UUID, uuid4

import pytest
from docling.datamodel.base_models import DoclingComponentType, ErrorItem, FailureCategory
from docling.exceptions import ConversionError
from llm.volgatech import VolgatechError, VolgatechTimeout
from sqlalchemy import event, select
from sqlalchemy.exc import DBAPIError

import indexer as indexer_module
import pipeline as pipeline_module
from converter import Converter
from database.models import Chunk, Document, DocumentAmendment
from pipeline import DocumentError, DocumentFailure, process_pdf, sample_text
from storage import original_path

PDF = b"%PDF-1.7\nSynthetic integration fixture"
CHECKSUM = hashlib.sha256(PDF).hexdigest()


def test_pipeline_rejects_non_pdf(tmp_path):
    # Arrange
    pdf = tmp_path / "not-a-pdf.pdf"
    pdf.write_bytes(b"Not a PDF")

    # Act
    with pytest.raises(DocumentFailure, match="invalid_pdf") as failure:
        process_pdf(pdf)

    # Assert
    assert failure.value.code is DocumentError.INVALID_PDF


def test_pipeline_rejects_pdf_over_page_limit(tmp_path, monkeypatch):
    # Arrange
    original = tmp_path / "source.pdf"
    original.write_bytes(PDF)
    pdf = MagicMock()
    pdf.__enter__.return_value = pdf
    pdf.__len__.return_value = pipeline_module.MAX_PDF_PAGES + 1
    monkeypatch.setattr(pipeline_module.pdfium, "PdfDocument", Mock(return_value=pdf))

    # Act
    with pytest.raises(DocumentFailure) as failure:
        process_pdf(original)

    # Assert
    assert failure.value.code is DocumentError.TOO_MANY_PAGES


def test_converter_rejects_partial_result_after_timeout(tmp_path, monkeypatch):
    # Arrange
    converter = Converter()
    error = ErrorItem(
        component_type=DoclingComponentType.PIPELINE, module_name="StandardPdfPipeline",
        error_message="Conversion time limit exceeded", category=FailureCategory.TIMEOUT,
    )
    monkeypatch.setattr(converter.converter, "convert", Mock(return_value=Mock(errors=[error])))

    # Act & Assert
    with pytest.raises(ConversionError, match="Conversion time limit exceeded"):
        converter.convert(tmp_path / "source.pdf")


@pytest.fixture
def pipeline_models(monkeypatch):
    converter, chunker, embedder = Mock(), Mock(), Mock()
    converter.convert.return_value.export_to_text.return_value = "Доступ в библиотеку с 9:00."
    chunker.chunk.return_value = [fixture_chunk()]
    embedder.embed_batch.return_value = [[1.0] * 768]
    monkeypatch.setattr(pipeline_module, "validate_pdf", Mock())
    monkeypatch.setattr(pipeline_module, "models", Mock(return_value=(converter, chunker, embedder)))
    return converter, chunker, embedder


@pytest.mark.parametrize("ocr_applied", [True, False])
def test_pipeline_chunks_the_converted_document_after_readability_check(tmp_path, monkeypatch, pipeline_models, ocr_applied):
    # Arrange
    original = tmp_path / "source.pdf"
    converter, chunker, embedder = pipeline_models
    converter.ocr_applied = ocr_applied
    document = converter.convert.return_value
    provider = Mock()
    provider.request_json.return_value = {"summary": "Режим работы библиотеки.", "verdict": "usable"}
    monkeypatch.setattr(pipeline_module.VolgatechProvider, "for_documents", Mock(return_value=provider))

    # Act
    chunks, used_ocr = process_pdf(original)

    # Assert
    converter.convert.assert_called_once_with(original)
    provider.request_json.assert_called_once_with(
        pipeline_module.PDF_READABILITY_INSTRUCTION,
        "Доступ в библиотеку с 9:00.",
        pipeline_module.PDF_READABILITY_RESPONSE_SCHEMA,
    )
    chunker.chunk.assert_called_once_with(document)
    embedder.embed_batch.assert_called_once_with([fixture_chunk()["text"]])
    assert chunks == [fixture_chunk()]
    assert used_ocr is ocr_applied


def test_pipeline_rejects_empty_text_before_calling_llm(tmp_path, monkeypatch, pipeline_models):
    # Arrange
    converter, chunker, _ = pipeline_models
    converter.convert.return_value.export_to_text.return_value = " \n"
    check_meaning = Mock()
    monkeypatch.setattr(pipeline_module, "check_meaning", check_meaning)

    # Act
    with pytest.raises(DocumentFailure) as failure:
        process_pdf(tmp_path / "source.pdf")

    # Assert
    assert failure.value.code is DocumentError.UNREADABLE_TEXT
    check_meaning.assert_not_called()
    chunker.chunk.assert_not_called()


@pytest.mark.parametrize(("provider_error", "error_code"), [
    (VolgatechTimeout("Timeout"), DocumentError.CHECKER_TIMEOUT),
    (VolgatechError("Unavailable"), DocumentError.CHECKER_UNAVAILABLE),
])
def test_pipeline_propagates_llm_errors_without_reconverting(tmp_path, monkeypatch, pipeline_models, provider_error, error_code):
    # Arrange
    original = tmp_path / "source.pdf"
    converter, chunker, _ = pipeline_models
    provider = Mock()
    provider.request_json.side_effect = provider_error
    monkeypatch.setattr(pipeline_module.VolgatechProvider, "for_documents", Mock(return_value=provider))

    # Act
    with pytest.raises(DocumentFailure) as failure:
        process_pdf(original)

    # Assert
    assert failure.value.code is error_code
    assert failure.value.__cause__ is provider_error
    converter.convert.assert_called_once_with(original)
    chunker.chunk.assert_not_called()


def test_pipeline_rejects_garbled_text_before_chunking(tmp_path, monkeypatch, pipeline_models):
    # Arrange
    converter, chunker, _ = pipeline_models
    provider = Mock()
    provider.request_json.return_value = {"summary": "", "verdict": "garbled"}
    monkeypatch.setattr(pipeline_module.VolgatechProvider, "for_documents", Mock(return_value=provider))

    # Act
    with pytest.raises(DocumentFailure) as failure:
        process_pdf(tmp_path / "source.pdf")

    # Assert
    assert failure.value.code is DocumentError.UNREADABLE_TEXT
    converter.convert.assert_called_once()
    chunker.chunk.assert_not_called()


def test_pipeline_rejects_an_empty_chunk_list(tmp_path, monkeypatch, pipeline_models):
    # Arrange
    _, chunker, embedder = pipeline_models
    chunker.chunk.return_value = []
    monkeypatch.setattr(pipeline_module, "check_meaning", Mock())

    # Act
    with pytest.raises(DocumentFailure) as failure:
        process_pdf(tmp_path / "source.pdf")

    # Assert
    assert failure.value.code is DocumentError.UNREADABLE_TEXT
    embedder.embed_batch.assert_not_called()


def test_readability_sample_includes_beginning_middle_and_end():
    # Arrange
    text = "a" * 1_000 + "b" * 1_000 + "c" * 1_000

    # Act
    sample = sample_text(text)

    # Assert
    assert sample.split("\n\n") == ["a" * 850, "b" * 850, "c" * 850]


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
    pdf = original_path(document_id)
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
        with pytest.raises(DBAPIError, match="division by zero"):
            indexer.index_document(document_id, file_path)
    finally:
        event.remove(engine, "commit", interrupt_publish)
    with indexer.sessions() as session:
        assert session.get(Document, document_id).status == "indexing"
        assert session.scalar(select(Chunk.id)) is None
    assert original_path(document_id).read_bytes() == PDF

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
    assert original_path(document_id).is_file()

    # Act
    indexer.delete_document(document_id)
    indexer.index_document(document_id, file_path)

    # Assert
    assert not original_path(document_id).exists()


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
    assert original_path(document_id).is_file()


def test_pipeline_error_is_persisted_and_duplicate_delivery_does_not_retry_it(indexer, monkeypatch):
    # Arrange
    document_id, file_path = register_pdf(indexer)
    pipeline = Mock(side_effect=DocumentFailure(DocumentError.CHECKER_UNAVAILABLE))
    monkeypatch.setattr(indexer_module, "process_pdf", pipeline)

    # Act
    indexer.index_document(document_id, file_path)
    indexer.index_document(document_id, file_path)

    # Assert
    pipeline.assert_called_once_with(original_path(document_id))
    with indexer.sessions() as session:
        document = session.get(Document, document_id)
        assert (document.status, document.error_code) == ("failed", "checker_unavailable")
    assert original_path(document_id).read_bytes() == PDF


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
        session.add(Document(id=document_id, title="Test", filename="test.pdf", checksum=CHECKSUM,
                             document_date=date(2024, 5, 6), status="queued"))
    original_path(document_id).write_bytes(PDF)
    return document_id, f"raw/{document_id}.pdf"


def fixture_chunk():
    return {"text": "Сведения о документе", "chunk_index": 0, "headings": [], "embedding": [1.0] * 768}
