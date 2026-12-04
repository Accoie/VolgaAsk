from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from llm.volgatech import VolgatechError

from .router import IntentRouter
from .state import Draft, Message


class RouteRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    draft: dict | None = None
    mode: Literal["auto", "document", "question", "revise"] = "auto"
    previous: dict | None = None
    history: str = ""
    choice: Literal["document", "question"] | None = None


def create_api(router: IntentRouter) -> APIRouter:
    """Публикует внутренний API выбора сценария."""
    api = APIRouter()

    @api.post("/chat-route")
    def chat_route(request: RouteRequest):
        draft = Draft.load(request.draft)
        if request.choice and not draft.routing_question:
            raise HTTPException(409, "Уточнение уже завершено.")
        message = Message(request.question, draft, request.mode, request.previous, request.history, request.choice)
        try:
            result = router.route(message)
        except VolgatechError as error:
            return {"draft": request.draft, "answer": str(error), "ragQuery": None, "document": None}
        return {"draft": result.draft, "answer": result.answer, "ragQuery": result.rag_query,
                "document": result.document}

    return api
