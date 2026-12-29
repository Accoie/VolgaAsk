"""Сопоставление дословных фрагментов без интерпретации текста моделью."""

import re
from collections.abc import Iterator

from .errors import FieldError
from .field_validation import FieldValidator
from .template_models import FieldType, FieldValue, TemplateField

NUMBER = re.compile(r"(?<![\w+\N{MINUS SIGN}-])[+\N{MINUS SIGN}-]?\d+(?:[.,:/-]\d+|[ \u00a0\u202f]\d{3}\b)*(?!\w)")


def literal_spans(text: str, fragment: str) -> Iterator[tuple[int, int]]:
    if not fragment:
        return
    start = text.find(fragment)
    while start >= 0:
        end = start + len(fragment)
        left_boundary = start == 0 or not is_word_character(text[start - 1])
        right_boundary = end == len(text) or not is_word_character(text[end])
        if left_boundary and right_boundary:
            yield start, end
        start = text.find(fragment, start + 1)


def is_word_character(character: str) -> bool:
    return character.isalnum() or character == "_"


def matches_single_choice(value: object, evidence: str, options: list[str]) -> bool:
    """Составной вариант имеет приоритет над его короткими частями."""
    if value not in options:
        return False
    quote = evidence.casefold()
    matches = [
        (start, -end, option)
        for option in options
        for start, end in literal_spans(quote, " ".join(option.casefold().split()))
    ]
    covered_until = 0
    for start, negative_end, option in sorted(matches):
        end = -negative_end
        if end <= covered_until and start < covered_until:
            continue
        if option != value:
            return False
        covered_until = end
    return bool(matches)


def contains_value(text: str, fragment: str) -> bool:
    """Не допускает усечения слов, составных номеров и чисел."""
    for start, end in literal_spans(text, fragment):
        if not any(char.isdecimal() for char in fragment):
            return True
        if not any(number.start() < start < number.end() or number.start() < end < number.end()
                   for number in NUMBER.finditer(text)):
            return True
    return False


def matches_evidence(field: TemplateField, value: FieldValue, quote: str, source: str) -> bool:
    """Сверяет значение с цитатой, а цитату с исходным текстом."""
    if not quote.strip() or not contains_value(source, quote):
        return False
    if field.type == FieldType.CHOICE:
        return matches_single_choice(value, quote, field.options)
    if field.type == FieldType.INTEGER:
        return type(value) is int and single_integer(quote) == value
    if not isinstance(value, str) or not value.strip():
        return False
    if field.type == FieldType.DATE:
        return matches_date(value, quote)
    return contains_value(quote, value)


def single_integer(text: str) -> int | None:
    numbers = NUMBER.findall(text)
    if len(numbers) != 1:
        return None
    return parse_integer(numbers[0])


def matches_date(value: str, quote: str) -> bool:
    """Разрешает изменение формата только для той же календарной даты."""
    numbers = NUMBER.findall(quote)
    if len(numbers) != 1:
        return False
    try:
        return FieldValidator.normalize_date(numbers[0]) == FieldValidator.normalize_date(value)
    except FieldError:
        return False


def parse_integer(text: str) -> int | None:
    text = text.replace("\N{MINUS SIGN}", "-")
    if not text.removeprefix("-").isdecimal() and not text.removeprefix("+").isdecimal():
        return None
    try:
        return int(text)
    except ValueError:
        return None
