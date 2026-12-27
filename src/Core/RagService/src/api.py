import json
import logging
from contextlib import asynccontextmanager

from llm.volgatech import VolgatechError, VolgatechProvider
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from processing.answer_service import AnswerService, Question

from configs.config import ModelsConfig
from database.search import PostgresKnowledgeSearchRepository
from knowledge_database import create_db_engine
from processing.generator import AnswerGenerator
from processing.retriever import DocumentFragmentRetriever

logger = logging.getLogger(__name__)

RAG_ANSWER_FAILED = "Не удалось получить ответ RAG. Проверьте доступность модели."


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Подключает индекс и модели поиска."""
    engine = create_db_engine()
    try:
        search = DocumentFragmentRetriever(PostgresKnowledgeSearchRepository(engine), ModelsConfig.RERANKER)
        app.state.answers = AnswerService(search, AnswerGenerator(VolgatechProvider()))
        yield
    finally:
        engine.dispose()


app = FastAPI(lifespan=lifespan)


def encode_sse_event(type: str, text: str = "", **metadata) -> str:
    """Кодирует одно SSE-событие."""
    payload = json.dumps({"type": type, "text": text, **metadata}, ensure_ascii=False)
    return f"data: {payload}\n\n"


async def answer(request: Question):
    """Преобразует результат сервиса в поток SSE."""
    try:
        async for message in app.state.answers.answer(request):
            yield encode_sse_event(**message)
    except VolgatechError as error:
        logger.warning("%s", error)
        yield encode_sse_event("error", str(error))
    except Exception:
        logger.exception("Ошибка генерации ответа")
        yield encode_sse_event("error", RAG_ANSWER_FAILED)


@app.post("/chat")
async def chat(request: Question):
    """Открывает поток ответа."""
    return StreamingResponse(answer(request), media_type="text/event-stream")
