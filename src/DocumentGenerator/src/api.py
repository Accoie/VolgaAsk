import base64
from dataclasses import asdict

from dotenv import load_dotenv
from fastapi import FastAPI, Response

from . import DocumentGenerator
from .dto import Message, MessageMode
from .form_filling.models import DialogSession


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
    document = generator.process_message(session, request.question, revise=request.mode == MessageMode.REVISE)
    file = None
    if document is not None:
        title, content = document
        file = {"title": title, "content": base64.b64encode(content).decode()}
    return {"answer": session.message, "session": asdict(session), "state": session.state, "file": file}
