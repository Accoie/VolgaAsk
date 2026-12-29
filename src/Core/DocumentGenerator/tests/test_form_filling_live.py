import os
from unittest.mock import Mock

import pytest
from document_generator.form_filling.context import build_form_context
from document_generator.form_filling.form_message_interpreter import FormMessageInterpreter
from document_generator.form_filling.form_state_dispatcher import FormStateDispatcher
from document_generator.form_filling.models import DialogSession, DialogState
from document_generator.form_filling.template_selector import TemplateSelector
from llm import load_local_environment
from llm.volgatech import VolgatechProvider
from template_contracts.template_models import DocumentTemplate, TemplateChoice

pytestmark = pytest.mark.skipif(os.getenv("RUN_GENERATOR_LIVE") != "1", reason="Ручная проверка API Волгатеха")


@pytest.mark.parametrize(
    ("message", "action", "state"),
    [
        ("Что указать в поле группы?", "reply", DialogState.COLLECTING_DATA),
        ("Больше не хочу заполнять заявление", "cancel", DialogState.COLLECTING_DATA),
    ],
)
def test_volgatech_understands_synthetic_form(message, action, state):
    # Arrange
    load_local_environment()
    interpreter = FormMessageInterpreter(VolgatechProvider())
    template = DocumentTemplate.model_validate(
        {
            "id": "form",
            "title": "Анкета",
            "description": "Синтетический тест",
            "fields": [
                {"key": "person", "label": "ФИО", "type": "string"},
                {"key": "group", "label": "Учебная группа", "type": "string"},
            ],
        }
    )
    session = DialogSession(state=state, template_id="form")
    session.values = {"person": "Тестов Иван Тестович"}
    session.message = "Какая у тебя группа?"

    # Act
    decision = interpreter.interpret_message(build_form_context(template, session, message))

    # Assert
    assert decision.action == action


def test_volgatech_revises_aid_reason(aid_template, aid_session):
    load_local_environment()
    dispatcher = FormStateDispatcher(FormMessageInterpreter(VolgatechProvider()))
    dispatcher.dispatch_state(aid_session, aid_template, "Смени причину обращения на «покупка лекарств»")
    assert aid_session.values == {"person": "Тестов Иван Иванович", "reason": "покупка лекарств"}


def test_volgatech_normalizes_values_before_rendering():
    # Arrange
    load_local_environment()
    template = DocumentTemplate.model_validate(
        {
            "id": "request",
            "title": "Анкета",
            "description": "Синтетический тест",
            "fields": [
                {"key": "count", "label": "Количество копий", "type": "integer"},
                {"key": "accepted", "label": "Согласие на получение", "type": "choice", "options": ["да", "нет"]},
            ],
        }
    )
    dispatcher = FormStateDispatcher(FormMessageInterpreter(VolgatechProvider(timeout=60)))
    session = DialogSession(state=DialogState.COLLECTING_DATA, template_id=template.id, message="Сколько копий нужно?")

    # Act
    dispatcher.dispatch_state(session, template, "Мне нужны две копии.")
    assert session.options == ["да", "нет"]
    dispatcher.dispatch_state(session, template, "да")

    # Assert
    assert session.values == {"count": 2, "accepted": "да"}
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    assert session.ready_to_render


def test_corrected_goal_excludes_rejected_template():
    load_local_environment()
    catalog = Mock()
    selector = TemplateSelector(catalog, VolgatechProvider())
    previous = [
        TemplateChoice(id="aid", title="Заявление на материальную помощь", description="Помощь", aliases=[]),
        TemplateChoice(id="name", title="Заявление об изменении ФИО", description="Смена ФИО", aliases=[]),
    ]

    selection = selector.select_template("Я хотел ФИО сменить, а не помощь материальную оформить", previous)

    assert selection.template_id == "name"
