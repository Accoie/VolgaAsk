from fastapi import FastAPI, HTTPException
from llm.http_api import create_model_api

from .intent import IntentDecision, Predictor, classify_intent
from .state import IntentRequest


def create_api(predict: Predictor) -> FastAPI:
    """Публикует внутренний API классификации намерений."""
    api = create_model_api()

    @api.post("/intent")
    def classify(request: IntentRequest) -> IntentDecision:
        if request.choice and not request.routing_question:
            raise HTTPException(409, "Уточнение уже завершено.")
        return classify_intent(request, predict)

    return api
