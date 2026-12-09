import os
from unittest.mock import Mock

import pytest
from dotenv import load_dotenv
from llm.volgatech import VolgatechProvider

from document_generator.dialog.agent import DialogAgent
from document_generator.dialog.manager import DialogManager
from document_generator.dialog.session import DialogSession, DialogState
from document_generator.templates.schemas import DocumentTemplate

pytestmark = pytest.mark.skipif(os.getenv("RUN_GENERATOR_LIVE") != "1", reason="Ручная проверка API Волгатеха")


@pytest.mark.parametrize(("message", "action", "state"), [
    ("Замени только имя на Алексей", "update", DialogState.COLLECTING_DATA),
    ("Что указать в поле группы?", "reply", DialogState.COLLECTING_DATA),
    ("Больше не хочу заполнять заявление", "cancel", DialogState.COLLECTING_DATA),
    ("Да, заполним", "accept_template", DialogState.AWAITING_TEMPLATE_CONFIRMATION),
])
def test_volgatech_understands_synthetic_form(message, action, state):
    # Arrange
    load_dotenv(".env")
    agent = DialogAgent(VolgatechProvider())
    template = DocumentTemplate.model_validate({
        "id": "form", "title": "Анкета", "description": "Синтетический тест",
        "fields": [{"key": "person", "label": "ФИО", "type": "string"},
                   {"key": "group", "label": "Учебная группа", "type": "string"}],
    })
    session = DialogSession(state=state, template_id="form")
    if state == DialogState.AWAITING_TEMPLATE_CONFIRMATION:
        session.message = "Заполнить тестовую анкету?"
    else:
        session.values = {"person": "Тестов Иван Тестович"}
        session.message = "Какая у тебя группа?"

    # Act
    decision = agent.decide(template, session, message)

    # Assert
    assert decision.action == action
    if action == "update":
        assert [(edit.key, edit.old, edit.new) for edit in decision.replacements] == [("person", "Иван", "Алексей")]


def test_volgatech_normalizes_values_and_presents_summary():
    # Arrange
    load_dotenv(".env")
    template = DocumentTemplate.model_validate({
        "id": "request", "title": "Анкета", "description": "Синтетический тест",
        "fields": [
            {"key": "count", "label": "Количество копий", "type": "integer"},
            {"key": "accepted", "label": "Согласие на получение", "type": "choice", "options": ["да", "нет"]},
        ],
    })
    registry = Mock()
    registry.get.return_value = template
    manager = DialogManager(registry, Mock(), DialogAgent(VolgatechProvider(timeout=60)), Mock())
    session = DialogSession(state=DialogState.COLLECTING_DATA, template_id=template.id,
                            message="Сколько копий нужно и согласны ли вы их получить?")

    # Act
    manager.handle(session, "Мне нужны две копии, получить их согласен.")

    # Assert
    assert session.values == {"count": 2, "accepted": "да"}
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    assert "**Количество копий**: 2" in session.message
    assert "**Согласие на получение**: да" in session.message
