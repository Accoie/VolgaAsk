from fastapi import APIRouter, HTTPException

from .intent import IntentDecision, Predictor, classify_intent
from .state import IntentRequest


def create_api(predict: Predictor) -> APIRouter:
    """Публикует внутренний API классификации намерений."""
    api = APIRouter()

    @api.post("/intent")
    def classify(request: IntentRequest) -> IntentDecision:
        if request.choice and not request.routing_question:
            raise HTTPException(409, "Уточнение уже завершено.")
        return classify_intent(request, predict)

    return api
