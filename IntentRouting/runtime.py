from fastapi import FastAPI
from llm.volgatech import VolgatechProvider

from document_generator import api as documents

from .api import create_api
from .router import IntentRouter
from .state import PublishedTemplate


def catalog() -> list[PublishedTemplate]:
    """Читает опубликованные шаблоны через интерфейс генератора."""
    return [PublishedTemplate(item.id, item.title, item.description, item.aliases)
            for item in documents.published_templates()]


def advance(question: str, session: dict | None, mode: str, template_id: str | None) -> dict:
    """Выполняет шаг заполнения через интерфейс генератора."""
    request = documents.Message(question=question, session=session, mode=mode, template_id=template_id)
    return documents.message(request)


model = VolgatechProvider()
app = FastAPI(lifespan=documents.lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(create_api(IntentRouter(catalog, advance, model.request_json)))
app.mount("/", documents.app)
