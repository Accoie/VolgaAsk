import re
from collections.abc import Iterator
from io import BytesIO

from docx import Document
from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechInvalidResponse

from .document_utils import clean_copy, text_nodes
from .prompts import ANONYMIZATION_PROMPT, ANONYMIZATION_RETRY
from .schemas import AnonymizationError
from .structured_fields import FIELD, field_replacement

MAX_BATCH_CHARS = 10_000
AMOUNT_PATTERN = re.compile(r"(?<!\w)\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?\s*(?:₽|%|руб\w*\b)", re.I)

REPLACEMENT_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "paragraph_index": {"type": "integer"},
        "original": {"type": "string"},
        "replacement": {"type": "string"},
    },
    "required": ["paragraph_index", "original", "replacement"],
    "additionalProperties": False,
}
REPLACEMENTS_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": REPLACEMENT_ITEM_SCHEMA}},
    "required": ["items"],
    "additionalProperties": False,
}


class Anonymizer:
    def __init__(self, model: BaseLLMProvider):
        """Подключает модель для подбора замен."""
        self.model = model

    def anonymize(self, stream: BytesIO) -> bytes:
        """Создаёт обезличенную копию DOCX в памяти."""
        document_copy, document_parts = clean_copy(Document(stream))
        nodes_by_paragraph = []
        for document_part in document_parts:
            for paragraph in document_part.xpath(".//w:p"):
                nodes_by_paragraph.append(text_nodes(paragraph))

        paragraph_texts = [paragraph_text(nodes) for nodes in nodes_by_paragraph]
        has_text = any(text.strip() for text in paragraph_texts)
        if not has_text:
            raise ValueError("В документе нет доступного текста.")

        replacements_by_paragraph = self._paragraph_mappings(paragraph_texts)
        apply_mappings(nodes_by_paragraph, replacements_by_paragraph)

        copy_stream = BytesIO()
        document_copy.save(copy_stream)
        return copy_stream.getvalue()

    def _paragraph_mappings(self, paragraph_texts: list[str]) -> list[dict[str, str]]:
        """Дополняет замены по правилам ответом модели."""
        replacements_by_paragraph, pending_indices = structured_mappings(paragraph_texts)
        pending_texts = [paragraph_texts[index] for index in pending_indices]
        batch_start = 0

        for batch in batches(pending_texts):
            batch_replacements = self._request_replacements(batch)
            batch_end = batch_start + len(batch)
            batch_indices = pending_indices[batch_start:batch_end]
            for paragraph_index, replacements in zip(batch_indices, batch_replacements, strict=True):
                replacements_by_paragraph[paragraph_index] = replacements
            batch_start = batch_end

        return replacements_by_paragraph

    def _request_replacements(self, batch_texts: list[str]) -> list[dict[str, str]]:
        """Запрашивает и проверяет замены для группы абзацев."""
        numbered_paragraphs = [
            {"paragraph_index": index, "text": text} for index, text in enumerate(batch_texts)
        ]
        prompts = (ANONYMIZATION_PROMPT, ANONYMIZATION_PROMPT + ANONYMIZATION_RETRY)
        for prompt in prompts:
            try:
                response = self.model.request_json(prompt, numbered_paragraphs, REPLACEMENTS_RESPONSE_SCHEMA)
            except VolgatechInvalidResponse:
                continue
            try:
                return validate_replacements(response["items"], batch_texts)
            except (ValueError, KeyError, TypeError):
                continue
        raise AnonymizationError("Модель дважды предложила некорректный набор замен.")


def structured_mappings(paragraph_texts: list[str]) -> tuple[list[dict[str, str]], list[int]]:
    """Подменяет подписанные реквизиты и отмечает остальные абзацы."""
    known_field_values = {}
    replacements_by_paragraph = [{} for _ in paragraph_texts]
    pending_indices = []
    for paragraph_index, text in enumerate(paragraph_texts):
        if field_match := FIELD.fullmatch(text):
            replacements_by_paragraph[paragraph_index] = field_replacement(field_match, known_field_values)
        elif text.strip():
            pending_indices.append(paragraph_index)

    return replacements_by_paragraph, pending_indices


def validate_replacements(items: list, paragraphs: list[str]) -> list[dict[str, str]]:
    """Собирает проверенные замены по номерам абзацев."""
    if not isinstance(items, list):
        raise ValueError

    replacements_by_paragraph: list[dict[str, str]] = [{} for _ in paragraphs]
    for item in items:
        paragraph_index, original, replacement = replacement_fields(item, len(paragraphs))
        paragraph_replacements = replacements_by_paragraph[paragraph_index]
        validate_fragment(paragraphs[paragraph_index], original, paragraph_replacements)
        if paragraph_replacements.setdefault(original, replacement) != replacement:
            raise ValueError

    return replacements_by_paragraph


def replacement_fields(item: dict, paragraph_count: int) -> tuple[int, str, str]:
    """Проверяет индекс абзаца и значения замены."""
    paragraph_index = item["paragraph_index"]
    original = item["original"]
    replacement = item["replacement"]
    valid_index = type(paragraph_index) is int and 0 <= paragraph_index < paragraph_count
    if not valid_index:
        raise ValueError
    if not isinstance(original, str) or not original.strip():
        raise ValueError
    if not isinstance(replacement, str) or not replacement.strip():
        raise ValueError
    same_value = original.casefold() == replacement.casefold()
    if same_value:
        raise ValueError

    return paragraph_index, original, replacement


def validate_fragment(text: str, original: str, paragraph_replacements: dict[str, str]) -> None:
    """Проверяет уникальность цитаты и границы замены."""
    fragment_start = text.find(original)
    unique_match = fragment_start >= 0 and fragment_start == text.rfind(original)
    if not unique_match:
        raise ValueError

    fragment_end = fragment_start + len(original)
    for amount in AMOUNT_PATTERN.finditer(text):
        overlaps_amount = fragment_start < amount.end() and amount.start() < fragment_end
        if overlaps_amount:
            raise AnonymizationError("Замена затрагивает сумму или ставку.")
    for existing_fragment in paragraph_replacements:
        if existing_fragment == original:
            continue
        existing_start = text.index(existing_fragment)
        existing_end = existing_start + len(existing_fragment)
        overlaps_fragment = fragment_start < existing_end and existing_start < fragment_end
        if overlaps_fragment:
            raise AnonymizationError("Цитаты пересекаются.")


def batches(texts: list[str]) -> Iterator[list[str]]:
    """Делит текст по границам абзацев."""
    batch: list[str] = []
    batch_char_count = 0
    for text in texts:
        paragraph_char_count = len(text)
        if paragraph_char_count > MAX_BATCH_CHARS:
            raise ValueError("Абзац превышает размер контекста обезличивания.")
        if batch_char_count + paragraph_char_count > MAX_BATCH_CHARS:
            yield batch
            batch, batch_char_count = [], 0
        batch.append(text)
        batch_char_count += paragraph_char_count
    if batch:
        yield batch


def apply_mappings(nodes_by_paragraph: list[list], replacements_by_paragraph: list[dict[str, str]]) -> None:
    """Применяет замены к текстовым узлам каждого абзаца."""
    for nodes, replacements in zip(nodes_by_paragraph, replacements_by_paragraph, strict=True):
        if not replacements:
            continue
        original_fragments = sorted(replacements, key=len, reverse=True)
        fragment_pattern = re.compile("|".join(re.escape(fragment) for fragment in original_fragments))
        replace_paragraph(nodes, fragment_pattern, replacements)


def replace_paragraph(nodes: list, fragment_pattern: re.Pattern[str], replacements: dict[str, str]) -> None:
    """Заменяет фрагменты с конца абзаца, сохраняя исходные позиции."""
    fragment_matches = list(fragment_pattern.finditer(paragraph_text(nodes)))
    if len(fragment_matches) != len(replacements):
        raise ValueError("Модель предложила пересекающиеся замены.")

    node_ranges = node_offsets(nodes)
    for match in reversed(fragment_matches):
        replace_node_span(node_ranges, match.start(), match.end(), replacements[match.group()])


def paragraph_text(nodes: list) -> str:
    """Собирает текст из узлов абзаца."""
    return "".join(node.text or "" for node in nodes)


def node_offsets(nodes: list) -> list[tuple]:
    """Определяет границы узлов в полном тексте абзаца."""
    node_ranges = []
    node_start = 0
    for node in nodes:
        node_end = node_start + len(node.text or "")
        node_ranges.append((node, node_start, node_end))
        node_start = node_end

    return node_ranges


def replace_node_span(node_ranges: list[tuple], fragment_start: int, fragment_end: int, replacement: str) -> None:
    """Вставляет замену в первый узел и удаляет остальные части цитаты."""
    for node, node_start, node_end in node_ranges:
        outside_fragment = node_end <= fragment_start or node_start >= fragment_end
        if outside_fragment:
            continue
        inserted_text = replacement if node_start <= fragment_start else ""
        node_text = node.text or ""
        text_before_fragment = node_text[:max(0, fragment_start - node_start)]
        text_after_fragment = node_text[fragment_end - node_start:]
        node.text = text_before_fragment + inserted_text + text_after_fragment
