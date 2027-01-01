from enum import StrEnum
from functools import cache
from pathlib import Path

import pypdfium2 as pdfium
from chunk_types import DocumentChunk, EmbeddedDocumentChunk
from instructions import PDF_READABILITY_INSTRUCTION
from llm.embeddings import Embedder
from llm.exceptions import VolgatechTimeoutError
from llm.volgatech import VolgatechProvider
from schemas import PDF_READABILITY_RESPONSE_SCHEMA, READABILITY_GARBLED, READABILITY_VERDICTS
from settings import ModelsConfig

MAX_PDF_PAGES = 2_000


class DocumentError(StrEnum):
    """Коды ошибок обработки, которые сохраняет индексатор."""

    INVALID_PDF = "invalid_pdf"
    UNREADABLE_TEXT = "unreadable_text"
    CONVERSION_FAILED = "conversion_failed"
    TOO_MANY_PAGES = "too_many_pages"
    CHECKER_TIMEOUT = "checker_timeout"
    CHECKER_UNAVAILABLE = "checker_unavailable"
    INDEX_FAILED = "index_failed"
    DELETE_FAILED = "delete_failed"


class DocumentProcessingError(Exception):
    """Указывает причину отказа в публикации."""

    def __init__(self, code: DocumentError) -> None:
        super().__init__(code)
        self.code = code

    @property
    def retryable(self) -> bool:
        return self.code in {DocumentError.CHECKER_TIMEOUT, DocumentError.CHECKER_UNAVAILABLE}


def process_pdf(path: Path) -> tuple[list[EmbeddedDocumentChunk], bool]:
    """Проверяет локальный PDF и возвращает фрагменты с эмбеддингами."""
    validate_pdf(path)
    converter, chunker, embedder = load_indexing_components()
    try:
        document = converter.convert(path)
    except OSError:
        raise
    except Exception as exc:
        raise DocumentProcessingError(DocumentError.CONVERSION_FAILED) from exc

    extracted_text = document.export_to_text(traverse_pictures=True).strip()
    if not extracted_text:
        raise DocumentProcessingError(DocumentError.UNREADABLE_TEXT)
    validate_text_readability(sample_document_text(extracted_text))

    chunks = chunker.chunk(document)
    if not chunks:
        raise DocumentProcessingError(DocumentError.UNREADABLE_TEXT)
    return embed_chunks(chunks, embedder), converter.ocr_applied


def embed_chunks(chunks: list[DocumentChunk], embedder: Embedder) -> list[EmbeddedDocumentChunk]:
    vectors = embedder.embed_batch([chunk["text"] for chunk in chunks])
    return [{**chunk, "embedding": vector} for chunk, vector in zip(chunks, vectors, strict=True)]


def validate_pdf(path: Path) -> None:
    """Проверяет сигнатуру и ограничение на число страниц."""
    with path.open("rb") as pdf:
        if pdf.read(5) != b"%PDF-":
            raise DocumentProcessingError(DocumentError.INVALID_PDF)
    try:
        with pdfium.PdfDocument(path) as pdf:
            if len(pdf) > MAX_PDF_PAGES:
                raise DocumentProcessingError(DocumentError.TOO_MANY_PAGES)
    except pdfium.PdfiumError as error:
        raise DocumentProcessingError(DocumentError.CONVERSION_FAILED) from error


def sample_document_text(text: str) -> str:
    """Возвращает короткий текст целиком или отрывки начала, середины и конца."""
    excerpt_length = 850
    if len(text) <= 3 * excerpt_length:
        return text
    middle_start = (len(text) - excerpt_length) // 2
    return "\n\n".join(
        (text[:excerpt_length], text[middle_start : middle_start + excerpt_length], text[-excerpt_length:])
    )


def validate_text_readability(sample: str) -> None:
    """Проверяет связность распознанного текста на модели Волгатеха."""
    try:
        result = VolgatechProvider.for_documents().request_json(
            PDF_READABILITY_INSTRUCTION,
            sample,
            PDF_READABILITY_RESPONSE_SCHEMA,
        )
        summary, verdict = result["summary"], result["verdict"]
        if not isinstance(summary, str) or verdict not in READABILITY_VERDICTS:
            raise ValueError("verdict")
    except VolgatechTimeoutError as exc:
        raise DocumentProcessingError(DocumentError.CHECKER_TIMEOUT) from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise DocumentProcessingError(DocumentError.CHECKER_UNAVAILABLE) from exc
    if verdict == READABILITY_GARBLED or not summary.strip():
        raise DocumentProcessingError(DocumentError.UNREADABLE_TEXT)


@cache
def load_indexing_components():
    """Загружает компоненты один раз на воркер."""
    from chunker import DocumentChunker
    from converter import PdfConverter

    return PdfConverter(), DocumentChunker(ModelsConfig.TOKENIZER), Embedder()
