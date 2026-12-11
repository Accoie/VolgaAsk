from collections.abc import Iterator
from dataclasses import dataclass, field
from io import BytesIO

from docx import Document
from docx.document import Document as WordDocument
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.parts.hdrftr import FooterPart, HeaderPart

COMPONENT_LABEL = "{urn:volgaask:component:v1}label"


@dataclass
class DocumentText:
    paragraphs: list[str] = field(default_factory=list)
    components: dict[int, list[tuple[int, int, str]]] = field(default_factory=dict)
    separators: list[str] = field(default_factory=list)

    def format(self, paragraphs: list[str]) -> str:
        return "".join(separator + text for separator, text in zip(self.separators, paragraphs, strict=True))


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
