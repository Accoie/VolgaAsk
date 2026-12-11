import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Annotated

from llm.volgatech import VolgatechError, VolgatechProvider
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from configs.config import ModelsConfig
from database.search import PostgresSearch
from database.session import create_db_engine
from processing.generator import Generator
from processing.retriever import Retriever

logger = logging.getLogger(__name__)

RAG_ANSWER_FAILED = "Не удалось получить ответ RAG. Проверьте доступность модели."


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Подключает индекс и модели поиска."""
    engine = create_db_engine()
    try:
        app.state.search = Retriever(PostgresSearch(engine), ModelsConfig.EMBEDDER, ModelsConfig.RERANKER)
        app.state.generation = Generator(VolgatechProvider())
        app.state.model_lock = asyncio.Lock()
        yield
    finally:
        engine.dispose()


app = FastAPI(lifespan=lifespan)


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    history: str = Field(default="", max_length=16000)


def event(kind: str, text: str = "") -> str:
    """Кодирует одно SSE-событие."""
    payload = json.dumps({"type": kind, "text": text}, ensure_ascii=False)
    return f"data: {payload}\n\n"


async def answer(request: Question):
    """Ищет контекст и передаёт ответ по частям."""
    try:
        async with app.state.model_lock:
            contexts = await asyncio.to_thread(app.state.search.contexts, request.question)
        if contexts:
            async for token in app.state.generation.generate_stream(request.question, contexts, request.history):
                yield event("token", token)
        else:
            yield event("token", "В базе пока нет документов для ответа.")
        yield event("done")
    except VolgatechError as error:
        logger.warning("%s", error)
        yield event("error", str(error))
    except Exception:
        logger.exception("Ошибка генерации ответа")
        yield event("error", RAG_ANSWER_FAILED)


@app.post("/chat")
async def chat(request: Question):
    """Открывает поток ответа."""
    return StreamingResponse(answer(request), media_type="text/event-stream")
