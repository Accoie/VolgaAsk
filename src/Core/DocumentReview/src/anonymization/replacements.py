import re

from ..schemas import AnonymizationError

AMOUNT_PATTERN = re.compile(r"(?<!\w)\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?\s*(?:₽|%|руб\w*\b)", re.I)


def validate_replacements(items: object, paragraphs: list[str]) -> list[dict[str, str]]:
    """Собирает проверенные замены по номерам абзацев."""
    if not isinstance(items, list):
        raise ValueError("Поле items должно содержать массив.")

    replacements_by_paragraph: list[dict[str, str]] = [{} for _ in paragraphs]
    for item in items:
        paragraph_index, original, replacement = extract_replacement_fields(item, len(paragraphs))
        paragraph_index = locate_paragraph(paragraphs, paragraph_index, original)
        paragraph_replacements = replacements_by_paragraph[paragraph_index]
        validate_fragment(paragraphs[paragraph_index], original, paragraph_replacements)
        if paragraph_replacements.setdefault(original, replacement) != replacement:
            raise ValueError(f"В абзаце {paragraph_index} предложены разные замены одной цитаты.")

    return replacements_by_paragraph


def locate_paragraph(paragraphs: list[str], suggested_index: int, quote: str) -> int:
    if quote in paragraphs[suggested_index]:
        return suggested_index
    matches = [index for index, text in enumerate(paragraphs) if quote in text]
    if len(matches) != 1:
        raise ValueError(f"Цитата из абзаца {suggested_index} не найдена однозначно.")
    return matches[0]


def extract_replacement_fields(item: object, paragraph_count: int) -> tuple[int, str, str]:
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
    if original.casefold() == replacement.casefold():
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


def replace_text(text: str, replacements: dict[str, str]) -> str:
    """Применяет проверенные цитаты за один проход без каскадных замен."""
    if not replacements:
        return text
    pattern = "|".join(re.escape(fragment) for fragment in sorted(replacements, key=len, reverse=True))
    return re.sub(pattern, lambda match: replacements[match.group()], text)
