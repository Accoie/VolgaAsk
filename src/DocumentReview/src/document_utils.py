from collections.abc import Iterator
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname, urlopen
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.document import Document as WordDocument
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.parts.hdrftr import FooterPart, HeaderPart

MAX_BYTES = 16 * 1024 * 1024
COMPONENT_LABEL = "{urn:volgaask:component:v1}label"


@dataclass
class DocumentText:
    paragraphs: list[str] = field(default_factory=list)
    components: dict[int, list[tuple[int, int, str]]] = field(default_factory=dict)
    separators: list[str] = field(default_factory=list)

    def format(self, paragraphs: list[str]) -> str:
        return "".join(separator + text for separator, text in zip(self.separators, paragraphs, strict=True))


def load_document(source: str | Path) -> BytesIO:
    """Читает и проверяет DOCX по ссылке или локальному пути."""
    document_bytes = read_document_bytes(source)
    if len(document_bytes) > MAX_BYTES:
        raise ValueError("Размер документа превышает 16 МиБ.")

    stream = BytesIO(document_bytes)
    validate_archive_size(stream)
    stream.seek(0)
    return stream


def extract_text(stream: BytesIO) -> DocumentText:
    """Извлекает абзацы, границы компонентов и разделители ячеек за один проход."""
    result = DocumentText()
    for part in document_parts(Document(stream)):
        for paragraph, separator in paragraphs_with_separators(part):
            text, spans = read_paragraph(paragraph)
            if spans:
                result.components[len(result.paragraphs)] = spans
            result.separators.append(separator if result.paragraphs else "")
            result.paragraphs.append(text)
    return result


def document_parts(source: WordDocument) -> Iterator[BaseOxmlElement]:
    """Возвращает тело документа и связанные колонтитулы."""
    yield source.element.body
    for relation in source.part.rels.values():
        if relation.is_external:
            continue
        target = relation.target_part
        if isinstance(target, (HeaderPart, FooterPart)):
            yield target.element


def paragraphs_with_separators(part: BaseOxmlElement):
    """Отделяет соседние ячейки строки табуляцией, остальные абзацы переносом."""
    previous_row = previous_cell = None
    for paragraph in part.xpath(".//w:p[not(ancestor::w:del or ancestor::w:moveFrom)]"):
        row = next(paragraph.iterancestors(qn("w:tr")), None)
        cell = next(paragraph.iterancestors(qn("w:tc")), None)
        next_cell = row is not None and row is previous_row and cell is not previous_cell
        yield paragraph, "\t" if next_cell else "\n"
        previous_row, previous_cell = row, cell


def read_paragraph(paragraph: BaseOxmlElement) -> tuple[str, list[tuple[int, int, str]]]:
    """Собирает видимый текст и позиции размеченных компонентов."""
    pieces = []
    spans = []
    offset = 0
    for text, label in paragraph_fragments(paragraph):
        end = offset + len(text)
        if label:
            spans.append((offset, end, label))
        pieces.append(text)
        offset = end
    return "".join(pieces), spans


def paragraph_fragments(paragraph: BaseOxmlElement):
    """Читает текст, табуляцию и переносы текущего абзаца без удалённых правок."""
    visible_nodes = (
        "(.//w:t | .//w:r/w:tab | .//w:br | .//w:cr)"
        "[not(ancestor::w:del or ancestor::w:moveFrom)]"
    )
    for node in paragraph.xpath(visible_nodes):
        if next(node.iterancestors(qn("w:p"))) is not paragraph:
            continue
        if node.tag == qn("w:t"):
            text = node.text or ""
        elif node.tag == qn("w:tab"):
            text = "\t"
        else:
            text = "\n"
        yield text, node.get(COMPONENT_LABEL)


def read_document_bytes(source: str | Path) -> bytes:
    """Читает содержимое с ограничением на размер входных данных."""
    url = urlsplit(str(source))
    if url.scheme in {"http", "https"}:
        with urlopen(str(source), timeout=30) as response:
            return response.read(MAX_BYTES + 1)

    if url.scheme == "file" and url.netloc not in {"", "localhost"}:
        raise ValueError("Ожидается локальная ссылка file.")
    path = Path(url2pathname(url.path)) if url.scheme == "file" else Path(source)
    with path.open("rb") as stream:
        return stream.read(MAX_BYTES + 1)


def validate_archive_size(stream: BytesIO) -> None:
    """Проверяет формат архива и размер распакованного DOCX."""
    try:
        with ZipFile(stream) as archive:
            uncompressed_size = sum(entry.file_size for entry in archive.infolist())
            if uncompressed_size > 4 * MAX_BYTES:
                raise ValueError("Слишком большой распакованный документ.")
    except BadZipFile:
        raise ValueError("Файл не является DOCX.") from None
