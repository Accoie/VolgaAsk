import json
from contextlib import asynccontextmanager

from database.search import PostgresKnowledgeSearchRepository
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from knowledge_database import create_db_engine
from llm.exception_handlers import describe_model_failure
from llm.exceptions import VolgatechError
from llm.volgatech import VolgatechProvider
from processing.answer_service import AnswerService, Question
from processing.generator import AnswerGenerator
from processing.retriever import DocumentFragmentRetriever
from volgaask_logging import configure_logging, get_logger

configure_logging()
logger = get_logger(__name__)

RAG_ANSWER_FAILED = "Не удалось получить ответ RAG. Проверьте доступность модели."


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Подключает индекс и модели поиска."""
    engine = create_db_engine()
    try:
        search = DocumentFragmentRetriever(PostgresKnowledgeSearchRepository(engine))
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
        yield encode_sse_event("error", describe_model_failure(error).message)
    except Exception:
        logger.exception("Ошибка генерации ответа")
        yield encode_sse_event("error", RAG_ANSWER_FAILED)


@app.post("/chat")
async def chat(request: Question):
    """Открывает поток ответа."""
    return StreamingResponse(answer(request), media_type="text/event-stream")
