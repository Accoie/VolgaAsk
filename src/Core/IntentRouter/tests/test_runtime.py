import json
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from intent_router.api import create_api
from llm.volgatech import VolgatechError

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def request_intent(predict: Mock, payload: dict[str, object]) -> Response:
    app = FastAPI()
    app.include_router(create_api(predict))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/intent", json=payload)


async def test_information_request_returns_only_intent_and_context():
    # Arrange
    predict = Mock(return_value={"action": "question", "topic": ""})

    # Act
    response = await request_intent(
        predict,
        {
            "question": "Как оформить материальную помощь?",
            "document_state": "COLLECTING_DATA",
            "document_message": "Укажите учебную группу.",
            "history": [{"question": "Хочу заполнить заявление.", "answer": "Укажите группу.", "parentTurnId": 2}],
        },
    )

    # Assert
    assert response.status_code == 200
    assert response.json() == {
        "action": "question",
        "topic": "",
        "kind": "new_question",
        "search_query": "Как оформить материальную помощь?",
        "reply": "",
    }
    predict.assert_called_once()
    context = json.loads(predict.call_args.args[1])
    assert context["история"][-1]["parentTurnId"] == 2
    assert context["история"][-1]["answer"] == "Укажите группу."
    assert context["этап черновика"] == "COLLECTING_DATA"
    assert context["последний вопрос по черновику"] == "Укажите учебную группу."
    assert context["последняя реплика пользователя"] == "Как оформить материальную помощь?"


async def test_rejects_choice_after_clarification_was_resolved():
    # Arrange
    predict = Mock()

    # Act
    response = await request_intent(predict, {"question": "Получить ответ", "choice": "question"})

    # Assert
    assert response.status_code == 409
    predict.assert_not_called()


async def test_missing_reply_cannot_cancel_document():
    predict = Mock(return_value={"action": "cancel", "reply": " "})

    response = await request_intent(predict, {"question": "Отмена", "document_state": "COLLECTING_DATA"})

    assert response.status_code == 200
    assert response.json()["action"] == "question"
    assert response.json()["search_query"] == "Отмена"


async def test_provider_failure_has_service_status():
    predict = Mock(side_effect=VolgatechError("offline"))

    response = await request_intent(predict, {"question": "Пауза"})

    assert response.status_code == 503
