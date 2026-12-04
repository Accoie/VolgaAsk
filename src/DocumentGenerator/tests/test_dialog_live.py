import os

import pytest
from dotenv import load_dotenv
from llm.volgatech import VolgatechProvider

from document_generator.dialog.agent import DialogAgent
from document_generator.dialog.session import DialogSession, DialogState
from document_generator.templates.schemas import DocumentTemplate

pytestmark = pytest.mark.skipif(os.getenv("RUN_GENERATOR_LIVE") != "1", reason="Ручная проверка API Волгатеха")


@pytest.mark.parametrize(("message", "action"), [
    ("Замени только имя на Алексей", "update"),
    ("Что указать в поле группы?", "reply"),
    ("Больше не хочу заполнять заявление", "cancel"),
])
def test_volgatech_understands_synthetic_form(message, action):
    # Arrange
    load_dotenv(".env")
    agent = DialogAgent(VolgatechProvider())
    template = DocumentTemplate.model_validate({
        "id": "form", "title": "Анкета", "description": "Синтетический тест",
        "fields": [{"key": "person", "label": "ФИО", "type": "string"},
                   {"key": "group", "label": "Учебная группа", "type": "string"}],
    })
    session = DialogSession(state=DialogState.COLLECTING_DATA, template_id="form",
                            values={"person": "Тестов Иван Тестович"}, message="Какая у тебя группа?")

    # Act
    decision = agent.decide(template, session, message)

    # Assert
    assert decision.action == action
    if action == "update":
        assert [(edit.key, edit.old, edit.new) for edit in decision.replacements] == [("person", "Иван", "Алексей")]
