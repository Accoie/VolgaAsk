import re
from collections.abc import Iterator

from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechInvalidResponse

from .prompts import ANONYMIZATION_PROMPT, ANONYMIZATION_RETRY
from .schemas import REPLACEMENTS_RESPONSE_SCHEMA, AnonymizationError
from .structured_fields import FIELD, component_replacement, field_replacement

MAX_BATCH_CHARS = 10_000
AMOUNT_PATTERN = re.compile(r"(?<!\w)\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?\s*(?:₽|%|руб\w*\b)", re.I)


class Anonymizer:
    """Обезличивает текст для проверки."""

    def __init__(self, model: BaseLLMProvider):
        """Подключает модель для подбора замен."""
        self.model = model

    def anonymize(self, paragraphs: list[str], *, components: dict[int, list[tuple[int, int, str]]] | None = None) -> list[str]:
        """Возвращает обезличенные абзацы в исходном порядке."""
        if not any(text.strip() for text in paragraphs):
            raise ValueError("В документе нет доступного текста.")

        components = components or {}
        known_values = {}
        fragments = []
        pending = []
        for index, text in enumerate(paragraphs):
            parts = []
            cursor = 0
            amounts = list(AMOUNT_PATTERN.finditer(text))
            for start, end, label in components.get(index, []):
                if any(start < amount.end() and amount.start() < end for amount in amounts):
                    continue
                replacement = component_replacement(label, text[start:end], known_values)
                if replacement is not None:
                    pending.append(text[cursor:start])
                    parts.extend([len(pending) - 1, replacement])
                    cursor = end
            pending.append(text[cursor:])
            parts.append(len(pending) - 1)
            fragments.append(parts)

        mappings = self._paragraph_mappings(pending, known_values)
        resolved = [replace_text(text, mapping) for text, mapping in zip(pending, mappings, strict=True)]
        return ["".join(resolved[part] if isinstance(part, int) else part for part in parts) for parts in fragments]

    def _paragraph_mappings(self, paragraph_texts: list[str], known_values: dict) -> list[dict[str, str]]:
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
        prompt = ANONYMIZATION_PROMPT
        for _ in range(2):
            try:
                response = self.model.request_json(prompt, numbered_paragraphs, REPLACEMENTS_RESPONSE_SCHEMA)
            except VolgatechInvalidResponse:
                reason = "Ответ должен быть объектом JSON."
            else:
                try:
                    return validate_replacements(response.get("items"), batch_texts)
                except AnonymizationError:
                    raise
                except ValueError as error:
                    reason = str(error)
            prompt = ANONYMIZATION_PROMPT + ANONYMIZATION_RETRY.format(reason=reason)
        raise AnonymizationError("Модель дважды предложила некорректный набор замен.")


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


def validate_replacements(items: object, paragraphs: list[str]) -> list[dict[str, str]]:
    """Собирает проверенные замены по номерам абзацев."""
    if not isinstance(items, list):
        raise ValueError("Поле items должно содержать массив.")

    replacements_by_paragraph: list[dict[str, str]] = [{} for _ in paragraphs]
    for item in items:
        paragraph_index, original, replacement = replacement_fields(item, len(paragraphs))
        if original not in paragraphs[paragraph_index]:
            matches = [index for index, text in enumerate(paragraphs) if original in text]
            if len(matches) != 1:
                raise ValueError(f"Цитата из абзаца {paragraph_index} не найдена однозначно.")
            paragraph_index = matches[0]
        paragraph_replacements = replacements_by_paragraph[paragraph_index]
        validate_fragment(paragraphs[paragraph_index], original, paragraph_replacements)
        if paragraph_replacements.setdefault(original, replacement) != replacement:
            raise ValueError(f"В абзаце {paragraph_index} предложены разные замены одной цитаты.")

    return replacements_by_paragraph


def replacement_fields(item: dict, paragraph_count: int) -> tuple[int, str, str]:
    """Проверяет индекс абзаца и значения замены."""
    if not isinstance(item, dict):
        raise ValueError("Каждый элемент items должен быть объектом.")
    paragraph_index = item.get("paragraph_index")
    original = item.get("original")
    replacement = item.get("replacement")
    if type(paragraph_index) is not int or not 0 <= paragraph_index < paragraph_count:
        raise ValueError("Используй целочисленный paragraph_index из входной записи.")
    if not isinstance(original, str) or not original.strip():
        raise ValueError(f"В абзаце {paragraph_index} укажи непустую цитату original.")
    if not isinstance(replacement, str) or not replacement.strip():
        raise ValueError(f"В абзаце {paragraph_index} укажи непустую замену.")
    same_value = original.casefold() == replacement.casefold()
    if same_value:
        raise ValueError(f"В абзаце {paragraph_index} замена совпала с исходным текстом.")

    return paragraph_index, original, replacement


def validate_fragment(text: str, original: str, paragraph_replacements: dict[str, str]) -> None:
    """Проверяет уникальность цитаты и границы замены."""
    fragment_start = text.find(original)
    unique_match = fragment_start >= 0 and fragment_start == text.rfind(original)
    if not unique_match:
        raise ValueError("Цитата original должна дословно встречаться ровно один раз в указанном абзаце.")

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


def replace_text(text: str, replacements: dict[str, str]) -> str:
    """Применяет проверенные цитаты за один проход без каскадных замен."""
    if not replacements:
        return text
    pattern = "|".join(re.escape(fragment) for fragment in sorted(replacements, key=len, reverse=True))
    return re.sub(pattern, lambda match: replacements[match.group()], text)
