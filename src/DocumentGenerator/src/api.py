import base64
from dataclasses import asdict

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Response

from . import DocumentGenerator
from .dto import Message, MessageMode
from .form_filling.models import DialogSession

TEMPLATE_UNAVAILABLE = "Шаблон недоступен."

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
    suggested = None
    if request.template_id:
        suggested = next((item for item in generator.template_repository.list_templates() if item.id == request.template_id), None)
        if not suggested:
            raise HTTPException(404, TEMPLATE_UNAVAILABLE)
    document = generator.process_message(
        session, request.question, revise=request.mode == MessageMode.REVISE, suggested=suggested
    )
    file = None
    if document is not None:
        title, content = document
        file = {"title": title, "content": base64.b64encode(content).decode()}
    return {"answer": session.message, "session": asdict(session), "state": session.state, "file": file}
