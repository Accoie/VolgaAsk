import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from httpx import ASGITransport, AsyncClient, Response
from intent_router.api import create_api
from llm.exceptions import VolgatechError, VolgatechInvalidResponseError

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def request_intent(predict: Mock, payload: dict[str, object]) -> Response:
    app = create_api(predict)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/intent", json=payload)


async def test_information_request_returns_only_intent_and_context():
    # Arrange
    predict = Mock(return_value={"action": "knowledge_question", "topic": ""})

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
        "action": "knowledge_question",
        "has_form_input": False,
        "topic": "",
        "question_kind": "new_question",
        "search_query": "Как оформить материальную помощь?",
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


async def test_cancel_needs_only_a_routing_decision():
    predict = Mock(return_value={"action": "cancel"})

    response = await request_intent(predict, {"question": "Отмена", "document_state": "COLLECTING_DATA"})

    assert response.status_code == 200
    assert response.json()["action"] == "cancel"
    predict.assert_called_once()


async def test_provider_failure_has_service_status():
    predict = Mock(side_effect=VolgatechError("offline"))

    response = await request_intent(predict, {"question": "Пауза"})

    assert response.status_code == 503
    assert "offline" not in response.text


async def test_invalid_prediction_returns_bad_gateway_after_retry():
    predict = Mock(side_effect=VolgatechInvalidResponseError("internal details"))

    response = await request_intent(predict, {"question": "Что ты умеешь?"})

    assert predict.call_count == 2
    assert response.status_code == 502
    assert "internal details" not in response.text


async def test_followup_response_matches_backend_contract():
    expected = json.loads(Path(__file__).with_name("intent-decision.json").read_text(encoding="utf-8"))
    predict = Mock(return_value={"action": "knowledge_question", "kind": "follow_up"})
    response = await request_intent(predict, {
        "question": "А на экзамене?",
        "history": [{"question": "Как начисляют баллы?", "answer": "По правилам"}],
    })
    assert response.json() == expected
