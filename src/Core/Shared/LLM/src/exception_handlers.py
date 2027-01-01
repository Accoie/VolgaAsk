"""Обработка сбоев модели во внутренних HTTP-сервисах."""

from http import HTTPStatus
from typing import NamedTuple

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .exceptions import VolgatechError, VolgatechInvalidResponseError

MODEL_UNAVAILABLE = "Модель временно недоступна."
INVALID_MODEL_RESPONSE = "Модель вернула некорректный ответ."


class ModelFailure(NamedTuple):
    status: HTTPStatus
    message: str


def describe_model_failure(error: VolgatechError) -> ModelFailure:
    """Скрывает технические подробности провайдера от пользователя."""
    if isinstance(error, VolgatechInvalidResponseError):
        return ModelFailure(HTTPStatus.BAD_GATEWAY, INVALID_MODEL_RESPONSE)
    return ModelFailure(HTTPStatus.SERVICE_UNAVAILABLE, MODEL_UNAVAILABLE)


def register_model_exception_handlers(app: FastAPI) -> None:
    """Регистрирует обработчик ошибок модели для HTTP-запросов."""
    @app.exception_handler(VolgatechError)
    async def handle_model_error(request: Request, error: VolgatechError) -> JSONResponse:
        failure = describe_model_failure(error)
        return JSONResponse({"detail": failure.message}, status_code=failure.status)
