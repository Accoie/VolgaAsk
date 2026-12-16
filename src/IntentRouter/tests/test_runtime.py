import json
from unittest.mock import Mock

from fastapi import FastAPI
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
    assert response.json() == {"action": "question", "topic": "", "kind": "new_question", "search_query": ""}
    predict.assert_called_once()
    instruction, context, schema = predict.call_args.args
    assert "template_id" not in instruction
    assert set(schema["properties"]) == {"action", "topic", "kind", "search_query"}
    assert json.loads(context) == {
        "история": [{"id": None, "parentTurnId": None, "kind": "new_question", "question": "Хочу заполнить заявление.", "answer": "Укажите группу."}],
        "этап черновика": "COLLECTING_DATA",
        "последний вопрос по черновику": "Укажите учебную группу.",
        "черновик отложен": False,
        "тема ожидающего уточнения": "",
        "есть готовый документ": False,
        "последняя реплика пользователя": "Как оформить материальную помощь?",
    }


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
