import os
import re
import subprocess
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory

import pypdfium2 as pdfium
from llm.volgatech import VolgatechProvider, VolgatechTimeout

from instructions import PDF_READABILITY_INSTRUCTION
from schemas import PDF_READABILITY_RESPONSE_SCHEMA, READABILITY_GARBLED, READABILITY_VERDICTS
from settings import ModelsConfig

PDF_SIGNATURE = b"%PDF-"
MAX_PDF_PAGES = 2_000
MAX_PAGE_TEXT_CHARS = 6_000
MIN_PAGES_WITH_TEXT_RATIO = 0.5
EMBEDDING_BATCH_SIZE = 32

READABILITY_EXCERPT_CHARS = 850
MAX_EXCERPT_START_CHARS = 350
LETTER_WORD_PATTERN = r"[а-яёa-z]{2,}"
LETTER_WORDS = re.compile(LETTER_WORD_PATTERN)
PAGE_WORDS = re.compile(LETTER_WORD_PATTERN, re.IGNORECASE)
VOWELS = re.compile(r"[аеёиоуыэюяaeiouy]")
REPLACEMENT_CHARACTER = "\uFFFD"
MIN_WORD_COUNT = 5
MIN_DISTINCT_WORD_COUNT = 3
MIN_LETTER_RATIO = 0.38
MAX_REPLACEMENT_CHARACTERS_PER_LETTER = 0.01
WORD_LENGTH_LIMIT = 30
MIN_PLAUSIBLE_WORD_RATIO = 0.7
MIN_TEXT_LAYER_WORDS = 3
SCAN_IMAGE_AREA_THRESHOLD = 0.75

OCR_SKIP_TEXT = "--skip-text"
OCR_FORCE = "--force-ocr"
OCR_LANGUAGES = "rus+eng"
OCR_WORKER_COUNT = 2
OCR_TIMEOUT_SECONDS = 1_800
TESSERACT_TIMEOUT_SECONDS = 120
TESSERACT_THREAD_LIMIT = 1
OCR_OPTIMIZATION_LEVEL = 0

INVALID_PDF = "invalid_pdf"
UNREADABLE_TEXT = "unreadable_text"
CONVERSION_FAILED = "conversion_failed"
TOO_MANY_PAGES = "too_many_pages"
INVALID_READABILITY_RESULT = "verdict"
CHECKER_TIMEOUT = "checker_timeout"
CHECKER_UNAVAILABLE = "checker_unavailable"
OCR_UNAVAILABLE = "ocr_unavailable"
OCR_TIMEOUT = "ocr_timeout"
OCR_FAILED = "ocr_failed"


class DocumentFailure(Exception):
    """Указывает причину отказа в публикации."""


def process_pdf(path: Path) -> tuple[list[dict], bool]:
    """Проверяет локальный PDF и возвращает фрагменты с эмбеддингами."""
    with path.open("rb") as pdf:
        if pdf.read(len(PDF_SIGNATURE)) != PDF_SIGNATURE:
            raise DocumentFailure(INVALID_PDF)
    with prepare_pdf(path) as (searchable_pdf, ocr_applied):
        return list(index_chunks(searchable_pdf)), ocr_applied


@contextmanager
def prepare_pdf(path):
    """Использует исходный текст или готовит временную копию с OCR."""
    try:
        check_pdf(path)
    except DocumentFailure as exc:
        if str(exc) != UNREADABLE_TEXT:
            raise
    else:
        yield path, False
        return

    with TemporaryDirectory(prefix="kb-ocr-") as directory:
        searchable = Path(directory) / "searchable.pdf"
        recognize(path, searchable, OCR_SKIP_TEXT)
        try:
            check_pdf(searchable)
        except DocumentFailure as exc:
            if str(exc) != UNREADABLE_TEXT:
                raise
            searchable.unlink()
            recognize(path, searchable, OCR_FORCE)
            check_pdf(searchable)
        yield searchable, True


def index_chunks(path: Path):
    """Конвертирует проверенный PDF и кодирует фрагменты."""
    converter, chunker, embedder = models()
    try:
        document = converter.convert(path)
    except OSError:
        raise
    except Exception as exc:
        raise DocumentFailure(CONVERSION_FAILED) from exc
    if not readable(document.export_to_text()):
        raise DocumentFailure(UNREADABLE_TEXT)
    chunks = chunker.chunk(document)
    if not chunks:
        raise DocumentFailure(UNREADABLE_TEXT)
    for offset in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
        batch = chunks[offset:offset + EMBEDDING_BATCH_SIZE]
        vectors = embedder.embed_batch([item["text"] for item in batch])
        for item, vector in zip(batch, vectors, strict=True):
            yield {**item, "embedding": vector}


def check_pdf(path: Path) -> None:
    """Проверяет текстовый слой и связность выборки страниц."""
    pages = read_pdf_pages(path)
    readable_pages = [text for text in pages if text.strip()]
    has_enough_text = len(readable_pages) >= len(pages) * MIN_PAGES_WITH_TEXT_RATIO
    if not has_enough_text or not readable(" ".join(readable_pages)):
        raise DocumentFailure(UNREADABLE_TEXT)
    check_meaning(sample_pages(readable_pages))


def read_pdf_pages(path: Path) -> list[str]:
    """Читает текст страниц, закрывая ресурсы PDF после использования."""
    try:
        with pdfium.PdfDocument(path) as pdf:
            if len(pdf) > MAX_PDF_PAGES:
                raise DocumentFailure(TOO_MANY_PAGES)
            pages = []
            for page in pdf:
                try:
                    pages.append(read_page_text(page))
                finally:
                    page.close()
            return pages
    except pdfium.PdfiumError as error:
        raise DocumentFailure(CONVERSION_FAILED) from error


def read_page_text(page: pdfium.PdfPage) -> str:
    """Извлекает текст и выявляет скан без текстового слоя."""
    text_page = page.get_textpage()
    try:
        page_text = text_page.get_text_bounded()[:MAX_PAGE_TEXT_CHARS]
        if scanned_page(page, page_text):
            raise DocumentFailure(UNREADABLE_TEXT)
        return page_text
    finally:
        text_page.close()


def sample_pages(pages: list[str]) -> str:
    """Собирает фрагменты первой, средней и последней страниц."""
    page_indices = sorted({0, len(pages) // 2, len(pages) - 1})
    excerpts = []
    for index in page_indices:
        text = pages[index]
        excerpt_start = min(MAX_EXCERPT_START_CHARS, max(0, len(text) - READABILITY_EXCERPT_CHARS))
        excerpts.append(text[excerpt_start:excerpt_start + READABILITY_EXCERPT_CHARS])
    return "\n\n".join(excerpts)


def check_meaning(sample: str) -> None:
    """Проверяет связность распознанного текста на модели Волгатеха."""
    try:
        result = VolgatechProvider.for_documents().request_json(
            PDF_READABILITY_INSTRUCTION, sample, PDF_READABILITY_RESPONSE_SCHEMA,
        )
        summary, verdict = result["summary"], result["verdict"]
        if not isinstance(summary, str) or verdict not in READABILITY_VERDICTS:
            raise ValueError(INVALID_READABILITY_RESULT)
    except VolgatechTimeout as exc:
        raise DocumentFailure(CHECKER_TIMEOUT) from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise DocumentFailure(CHECKER_UNAVAILABLE) from exc
    if verdict == READABILITY_GARBLED or not summary.strip():
        raise DocumentFailure(UNREADABLE_TEXT)


def readable(text):
    """Отсекает пустой текст, повреждённую кодировку и бессвязные наборы символов."""
    words = LETTER_WORDS.findall(text.casefold())
    if len(words) < MIN_WORD_COUNT or len(set(words)) < MIN_DISTINCT_WORD_COUNT:
        return False
    letters = sum(map(len, words))
    has_too_few_letters = letters < len(text.strip()) * MIN_LETTER_RATIO
    has_too_many_replacements = text.count(REPLACEMENT_CHARACTER) > letters * MAX_REPLACEMENT_CHARACTERS_PER_LETTER
    if has_too_few_letters or has_too_many_replacements:
        return False
    plausible_words = sum(bool(VOWELS.search(word)) and len(word) < WORD_LENGTH_LIMIT for word in words)
    return plausible_words >= len(words) * MIN_PLAUSIBLE_WORD_RATIO


def scanned_page(page, text):
    """Находит полноформатный скан с пустым текстовым слоем."""
    if len(PAGE_WORDS.findall(text)) >= MIN_TEXT_LAYER_WORDS:
        return False
    width, height = page.get_size()
    for image in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = image.get_bounds()
        image_area = abs((right - left) * (top - bottom))
        if image_area > width * height * SCAN_IMAGE_AREA_THRESHOLD:
            return True
    return False


def recognize(source, target, mode):
    """Добавляет текстовый слой локальным OCRmyPDF с русским Tesseract."""
    command = [
        "ocrmypdf", mode, "-l", OCR_LANGUAGES, "--jobs", str(OCR_WORKER_COUNT), "--deskew",
        "--tesseract-timeout", str(TESSERACT_TIMEOUT_SECONDS),
        "--output-type", "pdf", "--optimize", str(OCR_OPTIMIZATION_LEVEL),
        str(source), str(target),
    ]
    try:
        subprocess.run(
            command, check=True, timeout=OCR_TIMEOUT_SECONDS,
            env={**os.environ, "OMP_THREAD_LIMIT": str(TESSERACT_THREAD_LIMIT)},
        )
    except FileNotFoundError as exc:
        raise DocumentFailure(OCR_UNAVAILABLE) from exc
    except subprocess.TimeoutExpired as exc:
        raise DocumentFailure(OCR_TIMEOUT) from exc
    except subprocess.CalledProcessError as exc:
        raise DocumentFailure(OCR_FAILED) from exc


@cache
def models():
    """Загружает компоненты один раз на воркер."""
    from chunker import Chunker
    from converter import Converter
    from encoder import Embedder, load_embedding_model

    return (Converter(), Chunker(ModelsConfig.TOKENIZER),
            Embedder(load_embedding_model(ModelsConfig.EMBEDDER)))
