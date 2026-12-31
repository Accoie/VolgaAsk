from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO

from docx import Document
from docx.document import Document as WordDocument
from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement
from docx.parts.hdrftr import FooterPart, HeaderPart
from template_contracts.docx_parts import (
    COMPONENT_LABEL,
    HIDDEN_REVISIONS,
    iter_paragraph_tokens,
    iter_visible_paragraphs,
)


@dataclass(frozen=True)
class ReviewText:
    paragraphs: list[str]
    fields: list[tuple[str, str]]

    def wording_input(self, index: int) -> dict:
        """Показывает модели строку с одним ответом и скрытыми соседними полями."""
        label, value = self.fields[index]
        marker = field_marker(index)
        before, after = self.boundaries(index)
        return {"id": index, "marker": marker, "field": label, "answer": value, "line": before + value + after}

    def boundaries(self, index: int) -> tuple[str, str]:
        marker = field_marker(index)
        paragraph = next(line for line in self.paragraphs if marker in line)
        before, _, after = paragraph.partition(marker)
        return before, after

    @property
    def component_values(self) -> set[str]:
        return {value for _, value in self.fields}


def field_marker(index: int) -> str:
    return f"[field_{index}]"


def extract_review_text(stream: BytesIO) -> ReviewText:
    """Отделяет ответы для проверки стиля от обезличенной копии заявления."""
    document = Document(stream)
    fields: list[tuple[str, str]] = []
    paragraphs = []
    for part in document_parts(document):
        for paragraph in part.iter(qn("w:p")):
            if next(paragraph.iterancestors(*HIDDEN_REVISIONS), None) is not None:
                continue
            fragments = []
            for node, text in iter_paragraph_tokens(paragraph, visible_only=True):
                label = node.get(COMPONENT_LABEL)
                if label is not None and text:
                    fragments.append(field_marker(len(fields)))
                    fields.append((label, text))
                else:
                    fragments.append(text)
            paragraphs.append("".join(fragments))
    return ReviewText(paragraphs, fields)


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
