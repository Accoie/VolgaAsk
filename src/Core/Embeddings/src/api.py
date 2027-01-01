"""Общий сервис эмбеддингов для поиска документов и шаблонов."""

from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING, Literal

from fastapi import FastAPI
from llm.embeddings import MAX_BATCH_SIZE
from llm.hf_inference import SearchOptions
from pydantic import BaseModel, Field
from volgaask_logging import configure_logging

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

configure_logging()
MODEL_NAME = "deepvk/USER2-base"
MODEL_PATH = Path("/models") / MODEL_NAME.replace("/", "--")
inference_lock = Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Загружает одну модель до приёма запросов."""
    options = SearchOptions.from_environment()
    app.state.provider = options.search_provider
    app.state.cloud = options.cloud_client()
    if app.state.cloud is None:
        app.state.model = load_embedding_model()
    yield


app = FastAPI(lifespan=lifespan)


class EmbeddingRequest(BaseModel):
    """Пакет текстов одного назначения."""

    texts: list[str] = Field(min_length=1, max_length=MAX_BATCH_SIZE)
    prompt: Literal["search_query", "search_document"]


@app.post("/encode")
def encode_texts(request: EmbeddingRequest) -> list[list[float]]:
    """Сохраняет порядок документов и режим кодирования USER2."""
    if app.state.cloud is not None:
        return app.state.cloud.encode(MODEL_NAME, request.texts, request.prompt)
    with inference_lock:
        vectors = app.state.model.encode(request.texts, prompt_name=request.prompt)
    return vectors.tolist()


@app.get("/health")
def health() -> dict[str, str]:
    """Подтверждает готовность модели."""
    return {"model": MODEL_NAME, "provider": app.state.provider}


def load_embedding_model() -> "SentenceTransformer":
    """Использует локальный каталог или заполняет его при первом запуске."""
    from sentence_transformers import SentenceTransformer

    if (MODEL_PATH / "modules.json").is_file():
        return SentenceTransformer(str(MODEL_PATH), device="cpu", local_files_only=True)
    model = SentenceTransformer(MODEL_NAME, device="cpu")
    model.save_pretrained(str(MODEL_PATH))
    return model
