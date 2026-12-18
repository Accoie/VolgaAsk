from contextlib import closing
from math import isfinite
from threading import Lock
from zlib import error as CompressionError

import pypdfium2 as pdfium
from pypdfium2.raw import FPDF_PAGEOBJ_IMAGE
from template_contracts.docx_parts import read_parts

from .ocr.line_recognition import recognize_image
from .schemas import MAX_TEXT_LENGTH, TextBlock

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
WORD_BREAKS = {WORD + "tab": "\t", WORD + "br": "\n", WORD + "cr": "\n"}
MAX_PDF_PAGES = 20
MAX_PAGE_SIDE_PX = 2400
PDF_SCALE = 2.5
MIN_SCAN_AREA_FRACTION = 0.25
MIN_TEXT_LAYER_LETTERS = 80
# PDFium не поддерживает одновременные вызовы из нескольких потоков.
_pdf_lock = Lock()


def read_document(content: bytes, media_type: str) -> list[TextBlock]:
    """Сохраняет порядок строк для повторного выбора шаблона и подсветки полей."""
    match media_type:
        case "text/plain":
            text = _read_txt(content)
        case "application/pdf":
            text = _read_pdf(content)
        case _ if media_type == DOCX:
            text = _read_docx(content)
        case _:
            raise ValueError("Неподдерживаемый формат заявления.")
    if len(text) > MAX_TEXT_LENGTH:
        raise ValueError(f"В заявлении должно быть не более {MAX_TEXT_LENGTH} символов.")
    if not text.strip():
        raise ValueError("Не удалось найти текст в документе.")
    return [TextBlock(text=line.strip(), confidence=1.0, corners=[])
            for line in text.splitlines() if line.strip()]


def _read_txt(content: bytes) -> str:
    """Читает текст в UTF-8 или UTF-16 с меткой порядка байтов."""
    encoding = "utf-16" if content.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    try:
        text = content.decode(encoding)
    except UnicodeDecodeError as error:
        raise ValueError("Сохраните TXT в кодировке UTF-8.") from error
    if any(ord(char) < 32 and char not in "\r\n\t" for char in text):
        raise ValueError("Вместо TXT загружен двоичный файл.")
    return text


def _read_docx(content: bytes) -> str:
    """Собирает фрагменты абзацев, включая текст внутри таблиц."""
    try:
        parts = read_parts(content)
    except (RuntimeError, CompressionError, EOFError) as error:
        raise ValueError("Не удалось открыть DOCX. Проверьте файл и снимите защиту.") from error
    lines = []
    for root in parts.values():
        for paragraph in root.iter(WORD + "p"):
            lines.append("".join(
                (node.text or "") if node.tag == WORD + "t" else WORD_BREAKS.get(node.tag, "")
                for node in paragraph.iter()
            ))
    return "\n".join(lines)


def _read_pdf(content: bytes) -> str:
    """Читает текстовый слой и распознаёт сканы постранично."""
    try:
        with _pdf_lock, pdfium.PdfDocument(content) as pdf:
            if len(pdf) > MAX_PDF_PAGES:
                raise ValueError(f"В PDF должно быть не более {MAX_PDF_PAGES} страниц.")
            pages = []
            remaining = MAX_TEXT_LENGTH
            for page in pdf:
                with closing(page):
                    text = _page_text(page)
                remaining -= len(text)
                if remaining < 0:
                    raise ValueError(f"В заявлении должно быть не более {MAX_TEXT_LENGTH} символов.")
                pages.append(text)
            return "\n".join(pages)
    except pdfium.PdfiumError as error:
        raise ValueError("Не удалось прочитать PDF. Проверьте файл и снимите защиту.") from error


def _page_text(page: pdfium.PdfPage) -> str:
    """Ограничивает разрешение до выделения памяти под скан."""
    with closing(page.get_textpage()) as layer:
        if layer.count_chars() > MAX_TEXT_LENGTH:
            raise ValueError(f"В заявлении должно быть не более {MAX_TEXT_LENGTH} символов.")
        text = layer.get_text_bounded()
    size = page.get_size()
    if not all(isfinite(side) and side > 0 for side in size):
        raise ValueError("Некорректный размер страницы PDF.")
    if text.strip() and not _needs_page_ocr(page, size, text):
        return text
    scale = min(PDF_SCALE, MAX_PAGE_SIDE_PX / max(size))
    with closing(page.render(scale=scale)) as bitmap, bitmap.to_pil().convert("RGB") as image:
        recognized = [block.text for block in recognize_image(image)]
    lines = text.splitlines()
    known = {" ".join(line.casefold().split()) for line in lines}
    lines.extend(line for line in recognized if " ".join(line.casefold().split()) not in known)
    return "\n".join(lines)


def _needs_page_ocr(page: pdfium.PdfPage, size: tuple[float, float], text: str) -> bool:
    """Распознаёт скан, даже если на странице есть номер или короткий колонтитул."""
    letters = sum(char.isalpha() for char in text)
    if letters >= MIN_TEXT_LAYER_LETTERS:
        return False
    scan_area = size[0] * size[1] * MIN_SCAN_AREA_FRACTION
    for image in page.get_objects(filter=[FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = image.get_bounds()
        if not letters or (right - left) * (top - bottom) >= scan_area:
            return True
    return False
