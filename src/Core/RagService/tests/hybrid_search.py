"""Лексический поиск и объединение выдачи для экспериментов."""

import math
import re
import statistics
from collections import Counter

from database.models import Chunk
from retrieval_metrics import TOP_K

WORD = re.compile(r"[^\W_]+")
BM25_K1 = 1.2
BM25_B = 0.75
RRF_K = 60


class BM25:
    """Частоты вычисляются по фрагментам, порядок при равных оценках сохраняется."""

    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        self.term_counts = [Counter(WORD.findall(chunk.text.lower())) for chunk in chunks]
        self.average_length = statistics.mean(count.total() for count in self.term_counts) if chunks else 0
        frequencies = Counter(word for count in self.term_counts for word in count)
        self.inverse_frequencies = {
            word: math.log1p((len(chunks) - n + 0.5) / (n + 0.5)) for word, n in frequencies.items()
        }

    def _score(self, words: list[str], count: Counter[str]) -> float:
        length_ratio = count.total() / self.average_length
        normalization = BM25_K1 * (1 - BM25_B + BM25_B * length_ratio)
        return sum(
            self.inverse_frequencies[word] * (BM25_K1 + 1) * count[word] / (count[word] + normalization)
            for word in words
            if word in count
        )

    def search(self, question: str, limit: int = TOP_K) -> list[Chunk]:
        if not self.average_length:
            return self.chunks[:limit]
        words = list(dict.fromkeys(WORD.findall(question.lower())))
        scores = [self._score(words, count) for count in self.term_counts]
        order = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)
        return [self.chunks[i] for i in order[:limit]]


def fuse_rankings(vector: list[Chunk], lexical: list[Chunk], limit: int) -> list[Chunk]:
    """Равные веса, позиции с единицы. При равенстве сохраняется порядок векторной выдачи."""
    scores: dict[int, float] = {}
    candidates = {}
    for ranking in (vector, lexical):
        for rank, chunk in enumerate(ranking, 1):
            candidates.setdefault(chunk.id, chunk)
            scores[chunk.id] = scores.get(chunk.id, 0.0) + 1 / (RRF_K + rank)
    ranked_ids = sorted(scores, key=scores.__getitem__, reverse=True)
    return [candidates[key] for key in ranked_ids[:limit]]
