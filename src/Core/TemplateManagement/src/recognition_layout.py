"""Подписи и расположение полей опубликованного бланка для распознавания."""

from collections.abc import Iterator

from template_contracts.docx_editor import MARKER
from template_contracts.docx_parts import iter_visible_paragraphs, read_docx_parts
from volgaask_logging import get_logger

from .template_file_storage import read_file

CONTEXT_CHARS = 100
MAX_LAYOUT_CHARS = 6000
logger = get_logger(__name__)


def load_field_layout(file_key: str) -> list[str]:
    """Если бланк недоступен, распознавание продолжится по описаниям компонентов."""
    try:
        parts = read_docx_parts(read_file(file_key))
    except (OSError, ValueError):
        logger.warning("Не удалось прочитать расположение полей бланка.")
        return []

    excerpts = []
    remaining = MAX_LAYOUT_CHARS
    for root in parts.values():
        text = "\n".join(iter_visible_paragraphs(root))
        for excerpt in _field_excerpts(text, remaining):
            excerpts.append(excerpt)
            remaining -= len(excerpt)
    return excerpts


def _field_excerpts(text: str, budget: int) -> Iterator[str]:
    """Объединяет соседние подписи, сохраняя порядок и повторы маркеров Word."""
    start = end = 0
    for marker in MARKER.finditer(text):
        left = max(0, marker.start() - CONTEXT_CHARS)
        if not end or left > end:
            if end:
                yield text[start:end].strip()
                budget -= end - start
            start = left
            end = start
        if marker.end() - start > budget:
            end = min(end, marker.start())
            break
        end = min(len(text), marker.end() + CONTEXT_CHARS, start + budget)
    if end > start:
        yield text[start:end].strip()
