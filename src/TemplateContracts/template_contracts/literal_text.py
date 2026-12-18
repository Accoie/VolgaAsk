"""Сопоставление дословных фрагментов без интерпретации текста моделью."""

from collections.abc import Iterator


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
