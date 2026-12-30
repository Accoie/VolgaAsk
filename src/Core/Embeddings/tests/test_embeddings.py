"""Контракт общего сервиса и клиентов без загрузки весов."""

from unittest.mock import Mock

import numpy as np
import pytest
from fastapi.testclient import TestClient
from llm import embeddings
from src import api


@pytest.fixture(autouse=True)
def embedding_environment(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDER", "local")
    monkeypatch.setenv("EMBEDDINGS_URL", "http://embeddings.test")


def test_query_and_documents_share_one_model(monkeypatch):
    model = Mock()
    vector = [1.0] * embeddings.EMBEDDING_DIMENSIONS
    second = [0.5] * embeddings.EMBEDDING_DIMENSIONS
    model.encode.side_effect = [np.array([vector]), np.array([vector, second])]
    load = Mock(return_value=model)
    monkeypatch.setattr(api, "load_embedding_model", load)

    with TestClient(api.app) as client:

        def post(url, *, json, **kwargs):
            return client.post(url, json=json)

        monkeypatch.setattr(embeddings.httpx, "post", post)
        embedder = embeddings.Embedder()
        assert embedder.embed_text("Отпуск") == vector
        model.encode.assert_called_with(["Отпуск"], prompt_name="search_query")
        assert embedder.embed_batch(["А", "Б"]) == [vector, second]
        model.encode.assert_called_with(["А", "Б"], prompt_name="search_document")
    load.assert_called_once_with()


@pytest.mark.parametrize(
    "texts,prompt",
    [
        ([], "search_query"),
        (["текст"] * (api.MAX_BATCH_SIZE + 1), "search_document"),
        (["текст"], "unknown"),
    ],
)
def test_invalid_requests_are_rejected(texts, prompt):
    response = TestClient(api.app).post("/encode", json={"texts": texts, "prompt": prompt})
    assert response.status_code == 422


@pytest.mark.parametrize(
    "vectors",
    [
        [],
        [[0.0]],
        [[float("nan")] * embeddings.EMBEDDING_DIMENSIONS],
        [[True] * embeddings.EMBEDDING_DIMENSIONS],
    ],
    ids=["missing", "wrong-size", "non-finite", "boolean"],
)
def test_client_rejects_invalid_vectors(monkeypatch, vectors):
    response = Mock()
    response.json.return_value = vectors
    monkeypatch.setattr(embeddings.httpx, "post", Mock(return_value=response))

    with pytest.raises(ValueError):
        embeddings.Embedder().embed_text("Отпуск")


def test_client_splits_large_batches_preserving_order(monkeypatch):
    texts = [str(i) for i in range(api.MAX_BATCH_SIZE + 1)]
    batches = []

    def respond(url, *, json, **kwargs):
        batch = json["texts"]
        batches.append(batch)
        return Mock(json=lambda: [[float(text)] * embeddings.EMBEDDING_DIMENSIONS for text in batch])

    monkeypatch.setattr(embeddings.httpx, "post", respond)
    vectors = embeddings.Embedder().embed_batch(texts)

    assert batches == [texts[:-1], texts[-1:]]
    assert [int(vector[0]) for vector in vectors] == list(range(len(texts)))


def test_cloud_uses_query_prefix_without_loading_local_model(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDER", "hf")
    monkeypatch.setenv("HF_TOKEN", "test-token")
    load = Mock()
    monkeypatch.setattr(api, "load_embedding_model", load)
    vector = [0.2] * embeddings.EMBEDDING_DIMENSIONS
    post = Mock(return_value=Mock(json=lambda: [vector]))
    monkeypatch.setattr(embeddings.httpx, "post", post)
    with TestClient(api.app) as client:
        response = client.post("/encode", json={"texts": ["Отпуск"], "prompt": "search_query"})
        assert response.json() == [vector]
        assert post.call_args.kwargs["json"] == {"inputs": ["search_query: Отпуск"]}
    load.assert_not_called()


def test_cloud_requires_token(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDER", "hf")
    monkeypatch.setenv("HF_TOKEN", "")
    with pytest.raises(ValueError, match="HF_TOKEN"):
        api.SearchOptions.from_environment().cloud_client()
