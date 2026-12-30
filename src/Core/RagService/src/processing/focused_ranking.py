"""Поиск короткого отрывка для оценки каждого кандидата локальной моделью."""

import math
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass

MIN_WORD_LENGTH = 4
PREFIX_LENGTH = 5
WINDOW_CHARS = 170


@dataclass(frozen=True)
class Excerpt:
    text: str
    lexical_score: float


@dataclass(frozen=True)
class Term:
    prefix: str
    start: int
    end: int


def find_relevant_excerpts(question: str, texts: list[str]) -> list[Excerpt]:
    """Находит в каждом тексте окно с наибольшим весом разных слов вопроса."""
    prefixes = {term.prefix for term in _read_terms(question)}
    matches = []
    for text in texts:
        matching_terms = [term for term in _read_terms(text) if term.prefix in prefixes]
        matches.append(matching_terms)

    weights = _calculate_term_weights(matches)
    return [_select_window(text, terms, weights) for text, terms in zip(texts, matches, strict=True)]


def _read_terms(text: str) -> Iterator[Term]:
    """Сравниваем начала слов, чтобы учитывать разные окончания. Числа учитываем любой длины."""
    start = 0
    for end, character in enumerate(text + " "):
        if character.isalnum() or character == "_":
            continue
        word = text[start:end].lower()
        if len(word) >= MIN_WORD_LENGTH or word.isdigit():
            yield Term(word[:PREFIX_LENGTH], start, end)
        start = end + 1


def _calculate_term_weights(matches: list[list[Term]]) -> dict[str, float]:
    """Чем меньше фрагментов содержат слово, тем выше его вес."""
    frequencies: Counter[str] = Counter()
    for terms in matches:
        frequencies.update({term.prefix for term in terms})

    document_count = len(matches)
    return {prefix: math.log((document_count + 1) / count) for prefix, count in frequencies.items()}


def _select_window(text: str, terms: list[Term], weights: dict[str, float]) -> Excerpt:
    """При равных весах сохраняем первое окно, без совпадений берём начало текста."""
    best_start = 0
    best_score = 0.0
    for index, first in enumerate(terms):
        window = _terms_in_window(terms, index)
        if not window:
            continue
        prefixes = {term.prefix for term in window}
        score = sum(weights[prefix] for prefix in prefixes)
        if score <= best_score:
            continue
        best_score = score
        centered_start = (first.start + window[-1].end - WINDOW_CHARS) // 2
        best_start = max(0, min(len(text) - WINDOW_CHARS, centered_start))

    return Excerpt(text[best_start : best_start + WINDOW_CHARS], best_score)


def _terms_in_window(terms: list[Term], start_index: int) -> list[Term]:
    """Учитываем только слова, которые целиком поместились в окно."""
    end = terms[start_index].start + WINDOW_CHARS
    stop = start_index
    while stop < len(terms) and terms[stop].end <= end:
        stop += 1
    return terms[start_index:stop]
