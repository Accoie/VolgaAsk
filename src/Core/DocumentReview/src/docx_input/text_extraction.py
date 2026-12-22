from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO

from docx import Document
from docx.document import Document as WordDocument
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.parts.hdrftr import FooterPart, HeaderPart
from template_contracts.docx_parts import COMPONENT_LABEL, iter_visible_paragraphs


@dataclass(frozen=True)
class ReviewText:
    paragraphs: list[str]
    component_values: set[str]


def extract_review_text(stream: BytesIO) -> ReviewText:
    """Убирает подстановки редактора до обращения к модели."""
    document = Document(stream)
    values: set[str] = set()
    for part in document_parts(document):
        for node in part.iter(qn("w:t")):
            if COMPONENT_LABEL not in node.attrib or not node.text:
                continue
            values.add(node.text)
            node.text = "[поле документа]"
    return ReviewText(read_paragraphs(document), values)


def extract_text(stream: BytesIO) -> list[str]:
    return read_paragraphs(Document(stream))


def read_paragraphs(document: WordDocument) -> list[str]:
    """Извлекает текст абзацев, включая таблицы и колонтитулы."""
    return [line for part in document_parts(document) for line in iter_visible_paragraphs(part)]


def document_parts(source: WordDocument) -> Iterator[BaseOxmlElement]:
    """Возвращает тело документа и связанные колонтитулы."""
    yield source.element.body
    for relation in source.part.rels.values():
        if relation.is_external:
            continue
        target = relation.target_part
        if isinstance(target, (HeaderPart, FooterPart)):
            yield target.element
