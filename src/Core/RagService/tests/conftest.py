from unittest.mock import patch

import pytest


@pytest.fixture
def score_pairs(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDER", "local")
    monkeypatch.setenv("RERANKER_MODEL", "")
    monkeypatch.setenv("RERANKER_CANDIDATE_MULTIPLIER", "")
    monkeypatch.setenv("RERANKER_FOCUSED", "")
    with patch("processing.chunk_reranker.load_cross_encoder") as load:
        yield load.return_value.predict


@pytest.fixture
def query_embedder():
    with patch("processing.retriever.Embedder") as embedder:
        embedder.return_value.embed_text.return_value = [0.2]
        yield embedder.return_value
