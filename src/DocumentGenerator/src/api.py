import base64
from contextlib import asynccontextmanager
from dataclasses import asdict
from enum import StrEnum
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from template_actualizer.models import initialize_catalog

from .dialog.session import DialogSession
from .service import DocumentGenerator
from .templates.management import router

load_dotenv(".env")
generator = DocumentGenerator()


class MessageMode(StrEnum):
    START = "start"
    CONTINUE = "continue"
    REVISE = "revise"


class Message(BaseModel):
    question: str
    session: DialogSession | None = None
    mode: MessageMode = MessageMode.CONTINUE
    template_id: str | None = None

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
    return generator.registry.list_templates()

@app.post("/message")
def message(request: Message):
    """Выполняет выбранное действие с документом."""
    session = request.session if request.mode != MessageMode.START else None
    session = session or DialogSession()
    suggested = None
    if request.template_id:
        suggested = next((item for item in generator.registry.list_templates() if item.id == request.template_id), None)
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
