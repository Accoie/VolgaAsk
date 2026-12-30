"""Облачная векторизация и ранжирование поисковых фрагментов."""

from typing import Literal

import httpx
from pydantic import BaseModel, Field, FiniteFloat, SecretStr, TypeAdapter
from volgaask_settings import EnvironmentOptions

from .embeddings import TIMEOUT_SECONDS, validate_vectors


class SearchOptions(EnvironmentOptions):
    search_provider: Literal["local", "hf"] = "local"
    hf_token: SecretStr | None = None

    def cloud_client(self) -> "InferenceClient | None":
        if self.search_provider == "local":
            return None
        if not self.hf_token:
            raise ValueError("HF_TOKEN is required for SEARCH_PROVIDER=hf")
        return InferenceClient(self.hf_token)


class RankedText(BaseModel):
    index: int = Field(strict=True, ge=0)
    score: FiniteFloat = Field(strict=True)


RANKING_RESPONSE = TypeAdapter(list[RankedText])


def _scores_in_input_order(output: object, text_count: int) -> list[float]:
    """Проверяет, что для каждого отправленного текста есть ровно одна оценка."""
    ranks = RANKING_RESPONSE.validate_python(output)
    ranks.sort(key=lambda result: result.index)
    if [row.index for row in ranks] != list(range(text_count)):
        raise ValueError("Invalid HF ranking indices")
    return [row.score for row in ranks]


class InferenceClient:
    def __init__(self, token: SecretStr):
        self._token = token

    def _post(self, path: str, inputs: object) -> object:
        response = httpx.post(
            f"https://router.huggingface.co/hf-inference/models/{path}",
            headers={"Authorization": f"Bearer {self._token.get_secret_value()}"},
            json={"inputs": inputs}, timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json()

    def encode(self, model: str, texts: list[str], prompt: str) -> list[list[float]]:
        inputs = [f"{prompt}: {text}" for text in texts]
        vectors = self._post(f"{model}/pipeline/feature-extraction", inputs)
        return validate_vectors(vectors, len(texts))

    def rank(self, model: str, query: str, texts: list[str]) -> list[float]:
        output = self._post(model, {"query": query, "texts": texts})
        return _scores_in_input_order(output, len(texts))
