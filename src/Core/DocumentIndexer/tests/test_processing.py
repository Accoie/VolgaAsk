from unittest.mock import MagicMock, Mock

import pipeline as pipeline_module
import pytest
from chunk_types import DocumentChunk
from converter import PdfConverter
from docling.datamodel.base_models import DoclingComponentType, ErrorItem, FailureCategory
from docling.exceptions import ConversionError
from llm.exceptions import VolgatechError, VolgatechTimeoutError
from pipeline import DocumentError, DocumentProcessingError, process_pdf, sample_document_text

PDF = b"%PDF-1.7\nSynthetic integration fixture"


def test_pipeline_rejects_non_pdf(tmp_path):
    # Arrange
    pdf = tmp_path / "not-a-pdf.pdf"
    pdf.write_bytes(b"Not a PDF")

    # Act
    with pytest.raises(DocumentProcessingError, match="invalid_pdf") as failure:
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
    with pytest.raises(DocumentProcessingError) as failure:
        process_pdf(original)

    # Assert
    assert failure.value.code is DocumentError.TOO_MANY_PAGES


def test_converter_rejects_partial_result_after_timeout(tmp_path, monkeypatch):
    # Arrange
    converter = PdfConverter()
    error = ErrorItem(
        component_type=DoclingComponentType.PIPELINE,
        module_name="StandardPdfPipeline",
        error_message="Conversion time limit exceeded",
        category=FailureCategory.TIMEOUT,
    )
    monkeypatch.setattr(converter.converter, "convert", Mock(return_value=Mock(errors=[error])))

    # Act & Assert
    with pytest.raises(ConversionError, match="Conversion time limit exceeded"):
        converter.convert(tmp_path / "source.pdf")


@pytest.fixture
def pipeline_models(monkeypatch):
    converter, chunker, embedder = Mock(), Mock(), Mock()
    converter.convert.return_value.export_to_text.return_value = "Доступ в библиотеку с 9:00."
    chunker.chunk.return_value = [{"text": "Режим библиотеки", "chunk_index": 0, "page_numbers": [2]}]
    embedder.embed_batch.return_value = [[1.0] * 768]
    monkeypatch.setattr(pipeline_module, "validate_pdf", Mock())
    monkeypatch.setattr(pipeline_module, "load_indexing_components", Mock(return_value=(converter, chunker, embedder)))
    return converter, chunker, embedder


@pytest.mark.parametrize("ocr_applied", [True, False])
def test_pipeline_chunks_the_converted_document_after_readability_check(
    tmp_path, monkeypatch, pipeline_models, ocr_applied
):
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
    embedder.embed_batch.assert_called_once_with(["Режим библиотеки"])
    assert chunks == [{"text": "Режим библиотеки", "chunk_index": 0, "page_numbers": [2], "embedding": [1.0] * 768}]
    assert used_ocr is ocr_applied


def test_pipeline_rejects_empty_text_before_calling_llm(tmp_path, monkeypatch, pipeline_models):
    # Arrange
    converter, chunker, _ = pipeline_models
    converter.convert.return_value.export_to_text.return_value = " \n"
    validate_text_readability = Mock()
    monkeypatch.setattr(pipeline_module, "validate_text_readability", validate_text_readability)

    # Act
    with pytest.raises(DocumentProcessingError) as failure:
        process_pdf(tmp_path / "source.pdf")

    # Assert
    assert failure.value.code is DocumentError.UNREADABLE_TEXT
    validate_text_readability.assert_not_called()
    chunker.chunk.assert_not_called()


@pytest.mark.parametrize(
    ("provider_error", "error_code"),
    [
        (VolgatechTimeoutError("Timeout"), DocumentError.CHECKER_TIMEOUT),
        (VolgatechError("Unavailable"), DocumentError.CHECKER_UNAVAILABLE),
    ],
)
def test_pipeline_propagates_llm_errors_without_reconverting(
    tmp_path, monkeypatch, pipeline_models, provider_error, error_code
):
    # Arrange
    original = tmp_path / "source.pdf"
    converter, chunker, _ = pipeline_models
    provider = Mock()
    provider.request_json.side_effect = provider_error
    monkeypatch.setattr(pipeline_module.VolgatechProvider, "for_documents", Mock(return_value=provider))

    # Act
    with pytest.raises(DocumentProcessingError) as failure:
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
    with pytest.raises(DocumentProcessingError) as failure:
        process_pdf(tmp_path / "source.pdf")

    # Assert
    assert failure.value.code is DocumentError.UNREADABLE_TEXT
    converter.convert.assert_called_once()
    chunker.chunk.assert_not_called()


def test_pipeline_rejects_an_empty_chunk_list(tmp_path, monkeypatch, pipeline_models):
    # Arrange
    _, chunker, embedder = pipeline_models
    chunker.chunk.return_value = []
    monkeypatch.setattr(pipeline_module, "validate_text_readability", Mock())

    # Act
    with pytest.raises(DocumentProcessingError) as failure:
        process_pdf(tmp_path / "source.pdf")

    # Assert
    assert failure.value.code is DocumentError.UNREADABLE_TEXT
    embedder.embed_batch.assert_not_called()


def test_embedding_keeps_vectors_with_their_original_pages():
    chunks: list[DocumentChunk] = [
        {"text": text, "page_numbers": [index + 1], "chunk_index": index, "headings": []}
        for index, text in enumerate(["А", "Б", "В"])
    ]
    embedder = Mock()
    embedder.embed_batch.return_value = [[0.1], [0.2], [0.3]]

    embedded = pipeline_module.embed_chunks(chunks, embedder)

    embedder.embed_batch.assert_called_once_with(["А", "Б", "В"])
    assert [(chunk["page_numbers"], chunk["embedding"]) for chunk in embedded] == [
        ([1], [0.1]),
        ([2], [0.2]),
        ([3], [0.3]),
    ]


def test_readability_sample_includes_beginning_middle_and_end():
    # Arrange
    text = "a" * 1_000 + "b" * 1_000 + "c" * 1_000

    # Act
    sample = sample_document_text(text)

    # Assert
    assert len(sample) < len(text)
    assert sample.startswith("a") and "b" in sample and sample.endswith("c")
