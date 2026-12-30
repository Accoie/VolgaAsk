"""Ранжирование фрагментов без изменения их текста и метаданных."""

from collections.abc import Callable
from functools import partial

from configs.config import RerankerOptions
from database.models import Chunk
from llm.hf_inference import SearchOptions
from processing.focused_ranking import find_relevant_excerpts
from processing.local_reranker import LocalReranker
from utils.model_loader import load_cross_encoder

EXCERPT_CANDIDATES = 12
LEXICAL_WEIGHT = 2
MODEL_WEIGHT = 2
ScoreTexts = Callable[[str, list[str]], list[float]]


class ChunkReranker:
    """Выбирает способ оценки один раз при загрузке модели."""

    def __init__(self, options: RerankerOptions) -> None:
        self._score_texts: ScoreTexts
        cloud = SearchOptions.from_environment().cloud_client()
        if cloud is not None:
            self._use_excerpts = False
            self._score_texts = partial(cloud.rank, options.model)
            return

        self._use_excerpts = options.use_excerpts
        model = load_cross_encoder(options.model)
        self._score_texts = LocalReranker(model, focused=self._use_excerpts).score_texts

    def rank(self, question: str, candidates: list[Chunk], limit: int) -> list[Chunk]:
        """Возвращает исходные фрагменты в порядке убывания релевантности."""
        if not candidates:
            return []
        texts = [chunk.text for chunk in candidates]
        if self._use_excerpts:
            order = self._rank_excerpts(question, texts, limit)
        else:
            scores = self._score_texts(question, texts)
            order = _order_by_score(list(range(len(texts))), scores)
        return [candidates[index] for index in order[:limit]]

    def _rank_excerpts(self, question: str, texts: list[str], limit: int) -> list[int]:
        """Уточняет векторную выдачу сначала по словам, затем по оценке модели."""
        excerpts = find_relevant_excerpts(question, texts)
        vector_order = list(range(len(texts)))
        lexical_scores = [excerpt.lexical_score for excerpt in excerpts]
        preselected = _combine_rankings(vector_order, lexical_scores, LEXICAL_WEIGHT)
        selected = preselected[:max(EXCERPT_CANDIDATES, limit)]

        model_inputs = [excerpts[index].text for index in selected]
        model_scores = self._score_texts(question, model_inputs)
        return _combine_rankings(selected, model_scores, MODEL_WEIGHT)


def _combine_rankings(previous_order: list[int], scores: list[float], weight: int) -> list[int]:
    """Меньшая сумма позиций лучше. При равенстве сохраняем предыдущий порядок."""
    new_order = _order_by_score(previous_order, scores)
    positions = {index: position for position, index in enumerate(new_order)}
    combined = {}
    for previous_position, index in enumerate(previous_order):
        combined[index] = previous_position + weight * positions[index]
    return sorted(previous_order, key=combined.__getitem__)


def _order_by_score(indices: list[int], scores: list[float]) -> list[int]:
    """Привязывает оценки к индексам исходных фрагментов, включая одинаковые тексты."""
    by_index = dict(zip(indices, scores, strict=True))
    return sorted(indices, key=by_index.__getitem__, reverse=True)
