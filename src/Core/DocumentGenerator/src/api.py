import base64
from dataclasses import asdict

from fastapi import FastAPI, HTTPException, Response
from llm import load_local_environment
from llm.exceptions import VolgatechError
from volgaask_logging import configure_logging

from . import DocumentGenerator
from .dto import Message, MessageMode
from .errors import DocumentError
from .form_filling.models import DialogSession, DialogState

load_local_environment()
configure_logging()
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
    validate_message_action(request, session)
    if request.selected_template_id:
        session.template_id = request.selected_template_id
    needs_profile_keys = session.state == DialogState.AWAITING_DOCUMENT and request.profile is None
    if needs_profile_keys:
        return prepare_form(session, request.question, request.prepare_only)
    document = generator.process_message(
        session, request.question, revise=request.mode == MessageMode.REVISE,
        confirm=request.mode == MessageMode.CONFIRM, profile=request.profile,
    )
    return finish_form_step(session, document)


def validate_message_action(request: Message, session: DialogSession) -> None:
    if request.selected_template_id is not None:
        allowed = request.mode == MessageMode.SELECT and session.state == DialogState.AWAITING_DOCUMENT
        if not allowed or not any(item.id == request.selected_template_id and item.title == request.question
                                  for item in session.candidates):
            raise HTTPException(409, "Выбранный шаблон больше не доступен.")
        return
    if request.mode == MessageMode.SELECT and session.state == DialogState.AWAITING_DOCUMENT:
        raise HTTPException(409, "Выберите предложенную редакцию шаблона.")
    if request.mode == MessageMode.SELECT and request.question not in session.options:
        raise HTTPException(409, "Вариант больше не доступен.")
    if request.mode == MessageMode.CONFIRM and session.state != DialogState.AWAITING_GENERATION_CONFIRMATION:
        raise HTTPException(409, "Сводка ещё не готова.")


def prepare_form(session: DialogSession, question: str, prepare_only: bool = False):
    """Запрашивает у Backend только ключи полей выбранного бланка."""
    try:
        template = generator.select_document(session, question)
        if template is None:
            return serialize_form_response(session)
        keys = sorted({field.profile_key for field in template.fields if field.profile_key})
        if keys or prepare_only:
            return serialize_form_response(session) | {"requestedKeys": keys}
        generator.start_selected_form(session, template, {})
        generator.record_message_exchange(session, question)
        return finish_form_step(session)
    except (DocumentError, VolgatechError) as error:
        session.message = str(error)
    return serialize_form_response(session)


def finish_form_step(session: DialogSession, document: tuple[str, bytes] | None = None) -> dict:
    if document is None and session.ready_to_render:
        document = generator.render_completed_form(session)
    return serialize_form_response(session, document)


def serialize_form_response(session: DialogSession, document: tuple[str, bytes] | None = None) -> dict:
    """Сериализует состояние и готовый файл."""
    file = None
    if document is not None:
        title, content = document
        file = {"title": title, "content": base64.b64encode(content).decode()}
    saved = asdict(session)
    saved.pop("ready_to_render")
    return {"answer": session.message, "session": saved, "state": session.state, "file": file}
