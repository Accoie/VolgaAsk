from collections.abc import Iterator
from io import BytesIO

from docx import Document
from docx.document import Document as WordDocument
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.parts.hdrftr import FooterPart, HeaderPart


VISIBLE_PARAGRAPHS = ".//w:p[not(ancestor::w:del or ancestor::w:moveFrom)]"
VISIBLE_TEXT_NODES = (
    "(.//w:t | .//w:r/w:tab | .//w:br | .//w:cr)"
    "[not(ancestor::w:del or ancestor::w:moveFrom)]"
)


def extract_text(stream: BytesIO) -> list[str]:
    """Извлекает текст абзацев, включая таблицы и колонтитулы."""
    return [
        read_paragraph(paragraph)
        for part in document_parts(Document(stream))
        for paragraph in part.xpath(VISIBLE_PARAGRAPHS)
    ]


def document_parts(source: WordDocument) -> Iterator[BaseOxmlElement]:
    """Возвращает тело документа и связанные колонтитулы."""
    yield source.element.body
    for relation in source.part.rels.values():
        if relation.is_external:
            continue
        target = relation.target_part
        if isinstance(target, (HeaderPart, FooterPart)):
            yield target.element


def read_paragraph(paragraph: BaseOxmlElement) -> str:
    """Читает видимый текст, табуляцию и переносы текущего абзаца."""
    fragments = []
    for node in paragraph.xpath(VISIBLE_TEXT_NODES):
        if next(node.iterancestors(qn("w:p")), None) is not paragraph:
            continue

        if node.tag == qn("w:t"):
            fragments.append(node.text or "")
        elif node.tag == qn("w:tab"):
            fragments.append("\t")
        else:
            fragments.append("\n")
    return "".join(fragments)
