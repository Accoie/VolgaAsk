import re

from ..schemas import AnonymizationError

REPLACEMENT_ITEMS_NOT_ARRAY = "Поле items должно содержать массив."
AMBIGUOUS_QUOTE = "Цитата из абзаца {paragraph_index} не найдена однозначно."
CONFLICTING_REPLACEMENTS = "В абзаце {paragraph_index} предложены разные замены одной цитаты."
INVALID_REPLACEMENT_ITEM = "Каждый элемент items должен быть объектом."
INVALID_PARAGRAPH_INDEX = "Используй целочисленный paragraph_index из входной записи."
EMPTY_ORIGINAL_QUOTE = "В абзаце {paragraph_index} укажи непустую цитату original."
EMPTY_REPLACEMENT = "В абзаце {paragraph_index} укажи непустую замену."
UNCHANGED_REPLACEMENT = "В абзаце {paragraph_index} замена совпала с исходным текстом."
NON_UNIQUE_ORIGINAL_QUOTE = "Цитата original должна дословно встречаться ровно один раз в указанном абзаце."
PROTECTED_FINANCIAL_VALUE = "Замена затрагивает сумму или ставку."
OVERLAPPING_QUOTES = "Цитаты пересекаются."

AMOUNT_PATTERN = re.compile(r"(?<!\w)\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?\s*(?:₽|%|руб\w*\b)", re.I)


def validate_replacements(items: object, paragraphs: list[str]) -> list[dict[str, str]]:
    """Собирает проверенные замены по номерам абзацев."""
    if not isinstance(items, list):
        raise ValueError(REPLACEMENT_ITEMS_NOT_ARRAY)

    replacements_by_paragraph: list[dict[str, str]] = [{} for _ in paragraphs]
    for item in items:
        paragraph_index, original, replacement = replacement_fields(item, len(paragraphs))
        if original not in paragraphs[paragraph_index]:
            matches = [index for index, text in enumerate(paragraphs) if original in text]
            if len(matches) != 1:
                raise ValueError(AMBIGUOUS_QUOTE.format(paragraph_index=paragraph_index))
            paragraph_index = matches[0]
        paragraph_replacements = replacements_by_paragraph[paragraph_index]
        validate_fragment(paragraphs[paragraph_index], original, paragraph_replacements)
        if paragraph_replacements.setdefault(original, replacement) != replacement:
            raise ValueError(CONFLICTING_REPLACEMENTS.format(paragraph_index=paragraph_index))

    return replacements_by_paragraph


def replacement_fields(item: dict, paragraph_count: int) -> tuple[int, str, str]:
    """Проверяет индекс абзаца и значения замены."""
    if not isinstance(item, dict):
        raise ValueError(INVALID_REPLACEMENT_ITEM)
    paragraph_index = item.get("paragraph_index")
    original = item.get("original")
    replacement = item.get("replacement")
    if type(paragraph_index) is not int or not 0 <= paragraph_index < paragraph_count:
        raise ValueError(INVALID_PARAGRAPH_INDEX)
    if not isinstance(original, str) or not original.strip():
        raise ValueError(EMPTY_ORIGINAL_QUOTE.format(paragraph_index=paragraph_index))
    if not isinstance(replacement, str) or not replacement.strip():
        raise ValueError(EMPTY_REPLACEMENT.format(paragraph_index=paragraph_index))
    same_value = original.casefold() == replacement.casefold()
    if same_value:
        raise ValueError(UNCHANGED_REPLACEMENT.format(paragraph_index=paragraph_index))

    return paragraph_index, original, replacement


def validate_fragment(text: str, original: str, paragraph_replacements: dict[str, str]) -> None:
    """Проверяет уникальность цитаты и границы замены."""
    fragment_start = text.find(original)
    unique_match = fragment_start >= 0 and fragment_start == text.rfind(original)
    if not unique_match:
        raise ValueError(NON_UNIQUE_ORIGINAL_QUOTE)

    fragment_end = fragment_start + len(original)
    for amount in AMOUNT_PATTERN.finditer(text):
        overlaps_amount = fragment_start < amount.end() and amount.start() < fragment_end
        if overlaps_amount:
            raise AnonymizationError(PROTECTED_FINANCIAL_VALUE)
    for existing_fragment in paragraph_replacements:
        if existing_fragment == original:
            continue
        existing_start = text.index(existing_fragment)
        existing_end = existing_start + len(existing_fragment)
        overlaps_fragment = fragment_start < existing_end and existing_start < fragment_end
        if overlaps_fragment:
            raise AnonymizationError(OVERLAPPING_QUOTES)


def replace_text(text: str, replacements: dict[str, str]) -> str:
    """Применяет проверенные цитаты за один проход без каскадных замен."""
    if not replacements:
        return text
    pattern = "|".join(re.escape(fragment) for fragment in sorted(replacements, key=len, reverse=True))
    return re.sub(pattern, lambda match: replacements[match.group()], text)
