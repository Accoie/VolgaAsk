import base64
from contextlib import asynccontextmanager
from dataclasses import asdict

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from template_actualizer.models import initialize_catalog

from . import DocumentGenerator
from .document_templates.template_routes import router
from .dto import Message, MessageMode
from .form_filling.models import DialogSession

load_dotenv(".env")
generator = DocumentGenerator()


@asynccontextmanager
async def lifespan(app):
    """Подготавливает каталог в PostgreSQL до приёма запросов."""
    initialize_catalog()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(router)

@app.get("/templates/published")
def published_templates():
    """Возвращает названия и синонимы опубликованных шаблонов."""
    return generator.template_repository.list_templates()

@app.post("/message")
def message(request: Message):
    """Выполняет выбранное действие с документом."""
    session = request.session if request.mode != MessageMode.START else None
    session = session or DialogSession()
    suggested = None
    if request.template_id:
        suggested = next((item for item in generator.template_repository.list_templates() if item.id == request.template_id), None)
        if not suggested:
            raise HTTPException(404, "Шаблон недоступен.")
    document = generator.advance(
        session, request.question, revise=request.mode == MessageMode.REVISE, suggested=suggested
    )
    file = None
    if document is not None:
        title, content = document
        file = {"title": title, "content": base64.b64encode(content).decode()}
    return {"answer": session.message, "session": asdict(session), "state": session.state, "file": file}
