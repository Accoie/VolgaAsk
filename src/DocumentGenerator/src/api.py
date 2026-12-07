import base64
from contextlib import asynccontextmanager
from dataclasses import asdict
from enum import StrEnum
from io import BytesIO

from docx import Document
from docx.table import Table
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .dialog.session import DialogSession
from .rendering.pdf import MAX_DOCX_BYTES, pdf_response
from .service import DocumentGenerator
from .templates.database import initialize
from .templates.management import router

# Сигнатура локального заголовка ZIP, используемого форматом DOCX.
ZIP_LOCAL_FILE_HEADER = b"PK\x03\x04"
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
    initialize()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(router)

@app.post("/preview-pdf")
async def document_pdf(request: Request):
    """Готовит PDF из сохранённого файла пользователя."""
    data = bytearray()
    async for block in request.stream():
        data.extend(block)
        if len(data) > MAX_DOCX_BYTES:
            raise HTTPException(413, "Документ слишком большой для предпросмотра.")
    if not data.startswith(ZIP_LOCAL_FILE_HEADER):
        raise HTTPException(422, "Не удалось открыть DOCX.")
    return await run_in_threadpool(pdf_response, bytes(data))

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
        file = {"title": title, "content": base64.b64encode(content).decode(), "preview": preview_text(content)}
    return {"answer": session.message, "session": asdict(session), "state": session.state, "file": file}


def preview_text(content: bytes) -> str:
    """Извлекает текст абзацев и таблиц готового DOCX."""
    lines = []
    for block in Document(BytesIO(content)).iter_inner_content():
        if isinstance(block, Table):
            lines.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
        else:
            lines.append(block.text)
    return "\n".join(lines)
