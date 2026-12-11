import os

import httpx
from fastapi import FastAPI
from llm.volgatech import VolgatechProvider

from .api import create_api
from .router import IntentRouter
from .state import GeneratorMode, PublishedTemplate


GENERATOR_URL = os.getenv("GENERATOR_URL", "http://generator:8000").rstrip("/")
TEMPLATE_MANAGEMENT_URL = os.getenv("TEMPLATE_MANAGEMENT_URL", "http://template-management:8000").rstrip("/")
TEMPLATE_SEARCH_TIMEOUT_SECONDS = 60
DOCUMENT_TIMEOUT_SECONDS = 240


def find_templates(query: str) -> list[PublishedTemplate]:
    """Запрашивает кандидатов у сервиса управления шаблонами."""
    response = httpx.post(
        f"{TEMPLATE_MANAGEMENT_URL}/templates/search", json={"query": query}, timeout=TEMPLATE_SEARCH_TIMEOUT_SECONDS
    )
    response.raise_for_status()
    return [PublishedTemplate(**item) for item in response.json()]


def advance(question: str, session: dict | None, mode: GeneratorMode, template_id: str | None) -> dict:
    """Выполняет шаг заполнения через интерфейс генератора."""
    request = {"question": question, "session": session, "mode": mode, "template_id": template_id}
    response = httpx.post(f"{GENERATOR_URL}/message", json=request, timeout=DOCUMENT_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


model = VolgatechProvider()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(create_api(IntentRouter(find_templates, advance, model.request_json)))
