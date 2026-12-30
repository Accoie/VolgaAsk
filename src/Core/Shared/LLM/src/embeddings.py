"""Клиент общего сервиса векторизации USER2."""

import math

import httpx
from pydantic import HttpUrl
from pydantic_settings import SettingsConfigDict
from volgaask_settings import EnvironmentOptions

MAX_BATCH_SIZE = 32
EMBEDDING_DIMENSIONS = 768
TIMEOUT_SECONDS = 120
QUERY_PROMPT = "search_query"
DOCUMENT_PROMPT = "search_document"


class EmbeddingsOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="EMBEDDINGS_", frozen=True)

    url: HttpUrl


class Embedder:
    """Кодирует запросы и документы в одном пространстве поиска."""

    def __init__(self, options: EmbeddingsOptions | None = None):
        settings = options or EmbeddingsOptions.from_environment()
        self._url = str(settings.url).rstrip("/")

    def embed_text(self, text: str) -> list[float]:
        """Векторизует поисковый запрос."""
        return self._encode([text], QUERY_PROMPT)[0]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Векторизует документы в порядке входного списка."""
        vectors = []
        for offset in range(0, len(texts), MAX_BATCH_SIZE):
            batch = texts[offset:offset + MAX_BATCH_SIZE]
            vectors.extend(self._encode(batch, DOCUMENT_PROMPT))
        return vectors

    def _encode(self, texts: list[str], prompt: str) -> list[list[float]]:
        response = httpx.post(
            f"{self._url}/encode", json={"texts": texts, "prompt": prompt},
            timeout=TIMEOUT_SECONDS, trust_env=False,
        )
        response.raise_for_status()
        vectors = response.json()
        return validate_vectors(vectors, len(texts))


def validate_vectors(vectors: object, count: int) -> list[list[float]]:
    if not isinstance(vectors, list) or len(vectors) != count:
        raise ValueError("Число векторов не соответствует числу текстов")
    for vector in vectors:
        validate_vector(vector)
    return vectors


def validate_vector(vector: object) -> None:
    if not isinstance(vector, list) or len(vector) != EMBEDDING_DIMENSIONS:
        raise ValueError("Неверная размерность вектора")
    if not all(type(value) in (float, int) and math.isfinite(value) for value in vector):
        raise ValueError("Недопустимое значение вектора")
