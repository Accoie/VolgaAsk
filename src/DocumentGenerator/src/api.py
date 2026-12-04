import base64
import os
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from docx import Document
from docx.table import Table
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .config import Settings
from .dialog.session import DialogSession, DialogState
from .rendering.pdf import MAX_DOCX_BYTES, pdf_response
from .service import DocumentGenerator
from .templates.database import initialize
from .templates.management import router

settings = Settings.from_env()
generator = DocumentGenerator(settings)

@asynccontextmanager
async def lifespan(app):
    """Переносит штатный каталог до приёма запросов."""
    legacy = Path(os.getenv("DOCUMENT_TEMPLATES_DIR", settings.templates_dir))
    initialize(legacy if legacy.is_dir() else settings.templates_dir)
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
    if not data.startswith(b"PK\x03\x04"):
        raise HTTPException(422, "Не удалось открыть DOCX.")
    return await run_in_threadpool(pdf_response, bytes(data))


class Message(BaseModel):
    question: str
    session: DialogSession | None = None
    mode: Literal["start", "continue", "revise"] = "continue"
    template_id: str | None = None


@app.get("/templates/published")
def published_templates():
    """Возвращает названия и синонимы опубликованных шаблонов."""
    return generator.registry.list_templates()


def preview(path) -> str:
    """Извлекает текст абзацев и таблиц готового DOCX."""
    lines = []
    for block in Document(path).iter_inner_content():
        if isinstance(block, Table):
            lines.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
        else:
            lines.append(block.text)
    return "\n".join(lines)


@app.post("/message")
def message(request: Message):
    """Выполняет выбранное действие с документом."""
    session = request.session if request.mode != "start" else None
    session = session or DialogSession()
    suggested = None
    if request.template_id:
        suggested = next((item for item in generator.registry.list_templates() if item.id == request.template_id), None)
        if not suggested:
            raise HTTPException(404, "Шаблон недоступен.")
    session.output_path = None
    generator.advance(session, request.question, revise=request.mode == "revise", suggested=suggested)
    file = generated_file(session)
    return {"answer": session.message, "session": asdict(session), "state": session.state, "file": file}


def generated_file(session: DialogSession):
    """Читает готовый DOCX и удаляет временный файл."""
    if session.state != DialogState.GENERATED or not session.output_path:
        return None
    path = session.output_path
    try:
        file = {"title": generator.registry.get(session.template_id).title,
                "content": base64.b64encode(path.read_bytes()).decode(), "preview": preview(path)}
    finally:
        path.unlink(missing_ok=True)
    session.output_path = None
    session.message = "Документ сформирован."
    return file
