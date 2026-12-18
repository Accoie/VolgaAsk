from fastapi import APIRouter, HTTPException
from llm.volgatech import VolgatechError, VolgatechInvalidResponse

from .intent import IntentDecision, Predictor, classify_intent
from .state import IntentRequest


def create_api(predict: Predictor) -> APIRouter:
    """Публикует внутренний API классификации намерений."""
    api = APIRouter()

    @api.post("/intent")
    def classify(request: IntentRequest) -> IntentDecision:
        if request.choice and not request.routing_question:
            raise HTTPException(409, "Уточнение уже завершено.")
        try:
            return classify_intent(request, predict)
        except VolgatechInvalidResponse as error:
            raise HTTPException(502, "Некорректный ответ модели.") from error
        except VolgatechError as error:
            raise HTTPException(503, "Модель временно недоступна.") from error

    return api
