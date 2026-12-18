from enum import StrEnum
from functools import cache
from pathlib import Path

import pypdfium2 as pdfium
from llm.embeddings import Embedder
from llm.volgatech import VolgatechProvider, VolgatechTimeout

from instructions import PDF_READABILITY_INSTRUCTION
from schemas import PDF_READABILITY_RESPONSE_SCHEMA, READABILITY_GARBLED, READABILITY_VERDICTS
from settings import ModelsConfig

MAX_PDF_PAGES = 2_000
EMBEDDING_BATCH_SIZE = 32


class DocumentError(StrEnum):
    """Коды ошибок обработки, которые сохраняет индексатор."""

    INVALID_PDF = "invalid_pdf"
    UNREADABLE_TEXT = "unreadable_text"
    CONVERSION_FAILED = "conversion_failed"
    TOO_MANY_PAGES = "too_many_pages"
    CHECKER_TIMEOUT = "checker_timeout"
    CHECKER_UNAVAILABLE = "checker_unavailable"
    INDEX_FAILED = "index_failed"


class DocumentFailure(Exception):
    """Указывает причину отказа в публикации."""

    def __init__(self, code: DocumentError) -> None:
        super().__init__(code)
        self.code = code


def process_pdf(path: Path) -> tuple[list[dict], bool]:
    """Проверяет локальный PDF и возвращает фрагменты с эмбеддингами."""
    validate_pdf(path)
    converter, chunker, embedder = models()
    try:
        document = converter.convert(path)
    except OSError:
        raise
    except Exception as exc:
        raise DocumentFailure(DocumentError.CONVERSION_FAILED) from exc

    extracted_text = document.export_to_text(traverse_pictures=True).strip()
    if not extracted_text:
        raise DocumentFailure(DocumentError.UNREADABLE_TEXT)
    check_meaning(sample_text(extracted_text))

    chunks = chunker.chunk(document)
    if not chunks:
        raise DocumentFailure(DocumentError.UNREADABLE_TEXT)
    return embed_chunks(chunks, embedder), converter.ocr_applied


def embed_chunks(chunks: list[dict], embedder: Embedder) -> list[dict]:
    embedded_chunks = []
    for offset in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
        batch = chunks[offset:offset + EMBEDDING_BATCH_SIZE]
        vectors = embedder.embed_batch([chunk["text"] for chunk in batch])
        embedded_chunks.extend({**chunk, "embedding": vector} for chunk, vector in zip(batch, vectors, strict=True))
    return embedded_chunks


def validate_pdf(path: Path) -> None:
    """Проверяет сигнатуру и ограничение на число страниц."""
    with path.open("rb") as pdf:
        if pdf.read(5) != b"%PDF-":
            raise DocumentFailure(DocumentError.INVALID_PDF)
    try:
        with pdfium.PdfDocument(path) as pdf:
            if len(pdf) > MAX_PDF_PAGES:
                raise DocumentFailure(DocumentError.TOO_MANY_PAGES)
    except pdfium.PdfiumError as error:
        raise DocumentFailure(DocumentError.CONVERSION_FAILED) from error


def sample_text(text: str) -> str:
    """Возвращает короткий текст целиком или отрывки начала, середины и конца."""
    excerpt_length = 850
    if len(text) <= 3 * excerpt_length:
        return text
    middle_start = (len(text) - excerpt_length) // 2
    return "\n\n".join((text[:excerpt_length], text[middle_start:middle_start + excerpt_length], text[-excerpt_length:]))


def check_meaning(sample: str) -> None:
    """Проверяет связность распознанного текста на модели Волгатеха."""
    try:
        result = VolgatechProvider.for_documents().request_json(
            PDF_READABILITY_INSTRUCTION, sample, PDF_READABILITY_RESPONSE_SCHEMA,
        )
        summary, verdict = result["summary"], result["verdict"]
        if not isinstance(summary, str) or verdict not in READABILITY_VERDICTS:
            raise ValueError("verdict")
    except VolgatechTimeout as exc:
        raise DocumentFailure(DocumentError.CHECKER_TIMEOUT) from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise DocumentFailure(DocumentError.CHECKER_UNAVAILABLE) from exc
    if verdict == READABILITY_GARBLED or not summary.strip():
        raise DocumentFailure(DocumentError.UNREADABLE_TEXT)


@cache
def models():
    """Загружает компоненты один раз на воркер."""
    from chunker import Chunker
    from converter import Converter

    return Converter(), Chunker(ModelsConfig.TOKENIZER), Embedder()
