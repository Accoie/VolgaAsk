"""Пакетная оценка фрагментов локальной моделью."""

from collections import OrderedDict
from hashlib import sha256
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder

# Малые пакеты сокращают дополнение коротких фрагментов до длины самого длинного.
CPU_BATCH_SIZE = 2
EXCERPT_BATCH_SIZE = 6
EXCERPT_PAIR_TOKENS = 72
CACHE_CAPACITY = 2048


class LocalReranker:
    """Оценивает пары вопроса и текста, повторно используя известные оценки."""

    def __init__(self, model: "CrossEncoder", *, focused: bool = False) -> None:
        self._model = model
        self._batch_size = EXCERPT_BATCH_SIZE if focused else CPU_BATCH_SIZE
        if focused:
            model.max_seq_length = EXCERPT_PAIR_TOKENS
        self._scores: OrderedDict[bytes, float] = OrderedDict()
        self._lock = Lock()

    def score_texts(self, question: str, texts: list[str]) -> list[float]:
        """Сохраняет порядок входных текстов, включая повторяющиеся фрагменты."""
        keys = _pair_keys(question, texts)
        with self._lock:
            missing = self._find_uncached_texts(keys, texts)
            predictions = self._predict_scores(question, missing)
            self._scores.update(predictions)
            ordered_scores = [self._scores[key] for key in keys]
            self._refresh_cache(keys)
            return ordered_scores

    def _find_uncached_texts(self, keys: list[bytes], texts: list[str]) -> dict[bytes, str]:
        """Оставляет по одной копии каждой новой пары."""
        missing = {}
        for key, text in zip(keys, texts, strict=True):
            if key not in self._scores:
                missing[key] = text
        return missing

    def _predict_scores(self, question: str, missing: dict[bytes, str]) -> dict[bytes, float]:
        """Проверяет полноту ответа модели до записи оценок в кэш."""
        if not missing:
            return {}
        pairs = [(question, text) for text in missing.values()]
        values = self._model.predict(pairs, batch_size=self._batch_size, show_progress_bar=False)
        return dict(zip(missing, map(float, values), strict=True))

    def _refresh_cache(self, keys: list[bytes]) -> None:
        """Вытесняет пары, к которым обращались раньше всего."""
        for key in keys:
            self._scores.move_to_end(key)
        while len(self._scores) > CACHE_CAPACITY:
            self._scores.popitem(last=False)


def _pair_keys(question: str, texts: list[str]) -> list[bytes]:
    """Хранит в ключах только хеши вопроса и фрагментов."""
    question_hash = sha256(question.encode()).digest()
    return [sha256(question_hash + text.encode()).digest() for text in texts]
