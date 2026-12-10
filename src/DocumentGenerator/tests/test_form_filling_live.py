import os

import pytest
from dotenv import load_dotenv
from llm.volgatech import VolgatechProvider

from document_generator.form_filling.context import build_form_context
from document_generator.form_filling.form_message_interpreter import FormMessageInterpreter
from document_generator.form_filling.form_state_dispatcher import FormStateDispatcher
from document_generator.form_filling.models import DialogSession, DialogState
from template_management.template_models import DocumentTemplate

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
    interpreter = FormMessageInterpreter(VolgatechProvider())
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
    decision = interpreter.interpret_message(build_form_context(template, session, message))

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
    dispatcher = FormStateDispatcher(FormMessageInterpreter(VolgatechProvider(timeout=60)))
    session = DialogSession(state=DialogState.COLLECTING_DATA, template_id=template.id,
                            message="Сколько копий нужно и согласны ли вы их получить?")

    # Act
    dispatcher.dispatch_state(session, template, "Мне нужны две копии, получить их согласен.")

    # Assert
    assert session.values == {"count": 2, "accepted": "да"}
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    assert "**Количество копий**: 2" in session.message
    assert "**Согласие на получение**: да" in session.message
