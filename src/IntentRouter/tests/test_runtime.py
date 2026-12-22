import json
from unittest.mock import Mock

from fastapi import FastAPI
from llm.volgatech import VolgatechError
from fastapi.testclient import TestClient

from intent_router.api import create_api


def test_information_request_returns_only_intent_and_context():
    # Arrange
    predict = Mock(return_value={"action": "question", "topic": ""})
    app = FastAPI()
    app.include_router(create_api(predict))

    # Act
    response = TestClient(app).post("/intent", json={
        "question": "Как оформить материальную помощь?",
        "document_state": "COLLECTING_DATA",
        "document_message": "Укажите учебную группу.",
        "history": [{"question": "Хочу заполнить заявление.", "answer": "Укажите группу."}],
    })

    # Assert
    assert response.status_code == 200
    assert response.json() == {"action": "question", "topic": "", "kind": "new_question", "search_query": "Как оформить материальную помощь?", "reply": ""}
    predict.assert_called_once()
    context = json.loads(predict.call_args.args[1])
    assert context["история"][-1]["answer"] == "Укажите группу."
    assert context["этап черновика"] == "COLLECTING_DATA"
    assert context["последний вопрос по черновику"] == "Укажите учебную группу."
    assert context["последняя реплика пользователя"] == "Как оформить материальную помощь?"


def test_rejects_choice_after_clarification_was_resolved():
    # Arrange
    predict = Mock()
    app = FastAPI()
    app.include_router(create_api(predict))

    # Act
    response = TestClient(app).post("/intent", json={"question": "Получить ответ", "choice": "question"})

    # Assert
    assert response.status_code == 409
    predict.assert_not_called()


def test_missing_reply_cannot_cancel_document():
    app = FastAPI()
    app.include_router(create_api(Mock(return_value={"action": "cancel", "reply": " "})))

    response = TestClient(app).post("/intent", json={"question": "Отмена", "document_state": "COLLECTING_DATA"})

    assert response.status_code == 200
    assert response.json()["action"] == "question"
    assert response.json()["search_query"] == "Отмена"


def test_provider_failure_has_service_status():
    app = FastAPI()
    app.include_router(create_api(Mock(side_effect=VolgatechError("offline"))))

    response = TestClient(app).post("/intent", json={"question": "Пауза"})

    assert response.status_code == 503
