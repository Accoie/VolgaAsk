from unittest.mock import Mock

import pytest
from processing import local_reranker
from processing.local_reranker import LocalReranker


def test_reuses_scores_for_unchanged_texts_in_candidate_order():
    model = Mock()
    model.predict.side_effect = [[0.8, 0.1]]
    ranker = LocalReranker(model)

    assert ranker.score_texts("q", ["A", "B", "A"]) == [0.8, 0.1, 0.8]
    assert ranker.score_texts("q", ["B", "A"]) == [0.1, 0.8]
    model.predict.assert_called_once_with(
        [("q", "A"), ("q", "B")], batch_size=local_reranker.CPU_BATCH_SIZE, show_progress_bar=False,
    )


def test_only_changed_text_is_scored_again():
    model = Mock()
    model.predict.side_effect = [[0.8, 0.1], [0.6]]
    ranker = LocalReranker(model)
    ranker.score_texts("q", ["A", "B"])

    assert ranker.score_texts("q", ["B", "A2"]) == [0.1, 0.6]
    assert model.predict.call_args.args[0] == [("q", "A2")]


def test_same_text_requires_new_score_for_another_question():
    model = Mock()
    model.predict.side_effect = [[0.8], [0.4]]
    ranker = LocalReranker(model)
    ranker.score_texts("q", ["A"])

    assert ranker.score_texts("different", ["A"]) == [0.4]


def test_evicts_least_recently_used_pair(monkeypatch):
    monkeypatch.setattr(local_reranker, "CACHE_CAPACITY", 2)
    model = Mock()
    model.predict.side_effect = [[1, 2], [3], [2]]
    ranker = LocalReranker(model)
    ranker.score_texts("q", ["A", "B"])
    ranker.score_texts("q", ["A"])
    ranker.score_texts("q", ["C"])
    assert ranker.score_texts("q", ["A", "B"]) == [1, 2]
    assert model.predict.call_args.args[0] == [("q", "B")]


def test_incomplete_predictions_are_never_cached():
    model = Mock()
    model.predict.side_effect = [[0.1], [0.8, 0.9]]
    ranker = LocalReranker(model)
    with pytest.raises(ValueError):
        ranker.score_texts("q", ["A", "B"])
    assert ranker.score_texts("q", ["A", "B"]) == [0.8, 0.9]


def test_batch_larger_than_cache_returns_every_score(monkeypatch):
    monkeypatch.setattr(local_reranker, "CACHE_CAPACITY", 1)
    model = Mock()
    model.predict.return_value = [0.1, 0.9]
    ranker = LocalReranker(model)

    assert ranker.score_texts("q", ["A", "B", "A"]) == [0.1, 0.9, 0.1]
