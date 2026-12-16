import base64
from dataclasses import asdict

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Response
from .errors import DocumentError
from llm.volgatech import VolgatechError

from . import DocumentGenerator
from .dto import Message, MessageMode
from .form_filling.models import DialogSession, DialogState


load_dotenv(".env")
generator = DocumentGenerator()


app = FastAPI()


@app.get("/health", include_in_schema=False, status_code=204)
def health() -> Response:
    return Response(status_code=204)


@app.post("/message")
def message(request: Message):
    """Выполняет выбранное действие с документом."""
    session = request.session if request.mode != MessageMode.START else None
    session = session or DialogSession()
    if request.mode == MessageMode.SELECT and request.question not in session.options:
        raise HTTPException(409, "Вариант больше не доступен.")
    if request.mode == MessageMode.CONFIRM and session.state != DialogState.AWAITING_GENERATION_CONFIRMATION:
        raise HTTPException(409, "Сводка ещё не готова.")
    if session.state == DialogState.AWAITING_DOCUMENT and request.profile is None:
        return prepare_form(session, request.question)
    document = generator.process_message(
        session, request.question, revise=request.mode == MessageMode.REVISE,
        confirm=request.mode == MessageMode.CONFIRM, profile=request.profile,
    )
    return result(session, document)


def prepare_form(session: DialogSession, question: str):
    """Запрашивает у Backend только ключи полей выбранного бланка."""
    try:
        template = generator.select_document(session, question)
    except (DocumentError, VolgatechError) as error:
        session.message = str(error)
        return result(session)
    if template is None:
        return result(session)
    keys = sorted({field.profile_key for field in template.fields if field.profile_key})
    return result(session) | {"requestedKeys": keys}


def result(session: DialogSession, document=None):
    """Сериализует состояние и готовый файл."""
    if session.state == DialogState.AWAITING_GENERATION_CONFIRMATION:
        session.message += "\n\nПосле подтверждения обезличенная копия пройдёт проверку в GigaChat."
    file = None
    if document is not None:
        title, content = document
        file = {"title": title, "content": base64.b64encode(content).decode()}
    return {"answer": session.message, "session": asdict(session), "state": session.state, "file": file}
