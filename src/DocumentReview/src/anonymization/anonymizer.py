from collections.abc import Iterator

from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechInvalidResponse

from ..instructions.personal_data import PERSONAL_DATA_INSTRUCTION, REPLACEMENT_RETRY_INSTRUCTION
from ..schemas import REPLACEMENTS_RESPONSE_SCHEMA, AnonymizationError
from .replacements import AMOUNT_PATTERN, replace_text, validate_replacements
from .structured_fields import FIELD, component_replacement, field_replacement

MISSING_DOCUMENT_TEXT = "В документе нет доступного текста."
INVALID_REPLACEMENTS_AFTER_RETRY = "Модель дважды предложила некорректный набор замен."
ANONYMIZATION_PARAGRAPH_TOO_LONG = "Абзац превышает размер контекста обезличивания."
JSON_OBJECT_REQUIRED = "Ответ должен быть объектом JSON."

MAX_BATCH_CHARS = 10_000


class Anonymizer:
    """Обезличивает текст для проверки."""

    def __init__(self, model: BaseLLMProvider):
        """Подключает модель для подбора замен."""
        self.model = model

    def anonymize(self, paragraphs: list[str], *, components: dict[int, list[tuple[int, int, str]]] | None = None) -> list[str]:
        """Возвращает обезличенные абзацы в исходном порядке."""
        if not any(text.strip() for text in paragraphs):
            raise ValueError(MISSING_DOCUMENT_TEXT)

        components = components or {}
        known_values = {}
        free_text: list[str] = []
        component_values_by_paragraph = []
        for index, text in enumerate(paragraphs):
            component_values = split_at_personal_components(
                text, components.get(index, []), known_values, free_text
            )
            component_values_by_paragraph.append(component_values)

        mappings = self._collect_replacements(free_text, known_values)
        anonymized_fragments = (
            replace_text(text, replacements)
            for text, replacements in zip(free_text, mappings, strict=True)
        )
        return [
            join_anonymized_paragraph(anonymized_fragments, component_values)
            for component_values in component_values_by_paragraph
        ]

    def _collect_replacements(self, paragraph_texts: list[str], known_values: dict) -> list[dict[str, str]]:
        """Дополняет замены по правилам ответом модели."""
        replacements_by_paragraph, pending_indices = structured_mappings(paragraph_texts, known_values)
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
        prompt = PERSONAL_DATA_INSTRUCTION
        for _ in range(2):
            try:
                response = self.model.request_json(prompt, numbered_paragraphs, REPLACEMENTS_RESPONSE_SCHEMA)
            except VolgatechInvalidResponse:
                reason = JSON_OBJECT_REQUIRED
            else:
                try:
                    return validate_replacements(response.get("items"), batch_texts)
                except AnonymizationError:
                    raise
                except ValueError as error:
                    reason = str(error)
            prompt = PERSONAL_DATA_INSTRUCTION + REPLACEMENT_RETRY_INSTRUCTION.format(reason=reason)
        raise AnonymizationError(INVALID_REPLACEMENTS_AFTER_RETRY)


def split_at_personal_components(
    text: str, components: list[tuple[int, int, str]], known_values: dict, free_text: list[str]
) -> list[str]:
    """Отделяет свободный текст между компонентами и возвращает подстановки по порядку."""
    component_values = []
    cursor = 0
    amounts = list(AMOUNT_PATTERN.finditer(text))
    for start, end, label in components:
        overlaps_amount = any(start < amount.end() and amount.start() < end for amount in amounts)
        if overlaps_amount:
            continue
        replacement = component_replacement(label, text[start:end], known_values)
        if replacement is None:
            continue
        free_text.append(text[cursor:start])
        component_values.append(replacement)
        cursor = end
    free_text.append(text[cursor:])
    return component_values


def join_anonymized_paragraph(free_text: Iterator[str], component_values: list[str]) -> str:
    """Чередует обработанный свободный текст и подстановки размеченных компонентов."""
    parts = [next(free_text)]
    for value in component_values:
        parts.append(value)
        parts.append(next(free_text))
    return "".join(parts)


def structured_mappings(paragraph_texts: list[str], known_field_values: dict) -> tuple[list[dict[str, str]], list[int]]:
    """Подменяет подписанные реквизиты и отмечает остальные абзацы."""
    replacements_by_paragraph = [{} for _ in paragraph_texts]
    pending_indices = []
    for paragraph_index, text in enumerate(paragraph_texts):
        if field_match := FIELD.fullmatch(text):
            replacements_by_paragraph[paragraph_index] = field_replacement(field_match, known_field_values)
        elif text.strip():
            pending_indices.append(paragraph_index)

    return replacements_by_paragraph, pending_indices


def batches(texts: list[str]) -> Iterator[list[str]]:
    """Делит текст по границам абзацев."""
    batch: list[str] = []
    batch_char_count = 0
    for text in texts:
        paragraph_char_count = len(text)
        if paragraph_char_count > MAX_BATCH_CHARS:
            raise ValueError(ANONYMIZATION_PARAGRAPH_TOO_LONG)
        if batch_char_count + paragraph_char_count > MAX_BATCH_CHARS:
            yield batch
            batch, batch_char_count = [], 0
        batch.append(text)
        batch_char_count += paragraph_char_count
    if batch:
        yield batch
