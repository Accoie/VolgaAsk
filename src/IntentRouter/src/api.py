import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from llm.volgatech import VolgatechError

from .router import IntentRouter
from .state import ChatChoice, ChatMode, Draft, Message

ROUTING_QUESTION_ALREADY_RESOLVED = "Уточнение уже завершено."
GENERATOR_TIMEOUT = "Генератор документов не ответил вовремя."
TEMPLATE_UNAVAILABLE = "Шаблон недоступен."
GENERATOR_INVALID_RESPONSE = "Не удалось получить ответ от генератора документов."
GENERATOR_UNAVAILABLE = "Генератор документов недоступен."


class RouteRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    draft: dict | None = None
    mode: ChatMode = ChatMode.AUTO
    previous: dict | None = None
    history: str = ""
    choice: ChatChoice | None = None


def create_api(router: IntentRouter) -> APIRouter:
    """Публикует внутренний API выбора сценария."""
    api = APIRouter()

    @api.post("/chat-route")
    def chat_route(request: RouteRequest):
        draft = Draft.load(request.draft)
        if request.choice and not draft.routing_question:
            raise HTTPException(409, ROUTING_QUESTION_ALREADY_RESOLVED)
        message = Message(request.question, draft, request.mode, request.previous, request.history, request.choice)
        try:
            result = router.route(message)
        except VolgatechError as error:
            return {"draft": request.draft, "answer": str(error), "ragQuery": None, "document": None}
        except httpx.TimeoutException as error:
            raise HTTPException(504, GENERATOR_TIMEOUT) from error
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                raise HTTPException(404, TEMPLATE_UNAVAILABLE) from error
            raise HTTPException(502, GENERATOR_INVALID_RESPONSE) from error
        except httpx.RequestError as error:
            raise HTTPException(502, GENERATOR_UNAVAILABLE) from error
        return {"draft": result.draft, "answer": result.answer, "ragQuery": result.rag_query,
                "document": result.document}

    return api
