from unittest.mock import Mock

import pytest
from llm.volgatech import VolgatechError

from document_generator.dialog.agent import DialogAgent
from document_generator.dialog.manager import DialogManager
from document_generator.dialog.session import DialogSession, DialogState
from document_generator.errors import ProviderError
from document_generator.templates.schemas import DocumentTemplate


@pytest.fixture
def template():
    return DocumentTemplate.model_validate({
        "id": "form", "title": "Анкета", "description": "Бланк",
        "fields": [{"key": "person", "label": "ФИО", "type": "string"},
                   {"key": "code", "label": "Код", "type": "string", "constraints": {"pattern": "[0-9]{3}"}}],
    })


@pytest.fixture
def manager(template):
    registry = Mock()
    registry.get.return_value = template
    return DialogManager(registry, Mock(), DialogAgent(Mock()), Mock())


@pytest.fixture
def session():
    return DialogSession(state=DialogState.COLLECTING_DATA, template_id="form", message="Укажи ФИО.")


def decision(action, **fields):
    return {"action": action, "updates": {}, "replacements": [], "restore_fields": [], "reply": "", **fields}


@pytest.mark.parametrize(("action", "state"), [("accept_template", DialogState.COLLECTING_DATA),
                                              ("cancel", DialogState.CANCELLED)])
def test_answer_to_offer(manager, session, action, state):
    # Arrange
    session.state = DialogState.TEMPLATE_SUGGESTED
    session.initial_messages = ["хочу анкету, код 012"]
    manager.agent.provider.request_json.return_value = decision(
        action, document_request="хочу анкету", updates={"code": "012"} if action == "accept_template" else {})
    # Act
    manager.handle(session, "да" if action == "accept_template" else "нет")
    # Assert
    assert session.state == state
    assert session.values == ({"code": "012"} if action == "accept_template" else {})
    manager.registry.get.assert_called_once_with("form")
    manager.agent.provider.request_json.assert_called_once()


def test_request_cannot_be_used_as_field(manager, session):
    # Arrange
    session.state = DialogState.TEMPLATE_SUGGESTED
    session.initial_messages = ["хочу оформить анкету"]
    manager.agent.provider.request_json.return_value = decision("accept_template", document_request=session.initial_messages[0],
                                                                updates={"person": session.initial_messages[0]})
    # Act & Assert
    with pytest.raises(ProviderError):
        manager.handle(session, "да")
    assert session.values == {} and session.state == DialogState.TEMPLATE_SUGGESTED


def test_several_fields_then_confirm_latest_summary(manager, session):
    # Arrange
    manager.agent.provider.request_json.side_effect = [
        decision("update", updates={"person": "Тестов Иван", "code": "012"}),
        decision("update", updates={"person": "Тестов Пётр"}), decision("generate"),
    ]
    # Act
    manager.handle(session, "Тестов Иван, 012")
    manager.handle(session, "Запиши ФИО целиком: Тестов Пётр")
    # Assert
    assert session.state == DialogState.REVIEW and "Тестов Пётр" in session.message
    manager.renderer.render.assert_not_called()
    # Act
    manager.handle(session, "Всё правильно, создавай")
    # Assert
    assert session.state == DialogState.GENERATED
    manager.renderer.render.assert_called_once_with(manager.registry.get.return_value, {"person": "Тестов Пётр", "code": "012"})


def test_partial_revision_and_restore(manager, session):
    # Arrange
    session.state = DialogState.GENERATED
    session.values = {"person": "Иванов Иван Сергеевич", "code": "012"}
    manager.agent.provider.request_json.side_effect = [
        decision("update", replacements=[{"key": "person", "old": "Иван", "new": "Пётр"}]),
        decision("restore", restore_fields=["person"]),
    ]
    # Act
    manager.handle(session, "Поменяй только имя на Пётр", revise=True)
    # Assert
    assert session.values["person"] == "Иванов Пётр Сергеевич"
    assert session.state == DialogState.REVIEW
    # Act
    manager.handle(session, "Верни имя как было")
    # Assert
    assert session.values == {"person": "Иванов Иван Сергеевич", "code": "012"}
    assert not session.changes
    manager.renderer.render.assert_not_called()


@pytest.mark.parametrize(("response", "message", "notice"), [
    (decision("reply", reply="Код состоит из трёх цифр."), "Что за код?", "трёх цифр"),
    (decision("update", updates={"code": "абв"}), "абв", "формату"),
    (decision("generate"), "Создавай", "Осталось указать"),
])
def test_unfinished_form_waits_for_data(manager, session, response, message, notice):
    # Arrange
    manager.agent.provider.request_json.return_value = response
    # Act
    manager.handle(session, message)
    # Assert
    assert session.state == DialogState.COLLECTING_DATA and session.values == {}
    assert notice in session.message
    manager.renderer.render.assert_not_called()


@pytest.mark.parametrize("response", [
    {"action": "unexpected"},
    decision("update", updates={"unknown": "012", "code": "012"}),
    decision("update", updates={"person": "Выдумано", "code": "012"}),
    decision("generate", updates={"code": "012"}),
    decision("update", replacements=[{"key": "person", "old": "Иван", "new": "012"}]),
    VolgatechError("Модель недоступна"),
])
def test_failed_revision_preserves_generated_form(manager, session, response):
    # Arrange
    session.state = DialogState.GENERATED
    session.values = {"person": "Иван Иван", "code": "123"}
    provider = manager.agent.provider.request_json
    if isinstance(response, Exception):
        provider.side_effect = response
    else:
        provider.return_value = response
    # Act & Assert
    with pytest.raises((ProviderError, VolgatechError)):
        manager.handle(session, "Замени на 012", revise=True)
    assert session.values == {"person": "Иван Иван", "code": "123"}
    assert session.state == DialogState.GENERATED and not session.changes
    manager.renderer.render.assert_not_called()

def test_stale_summary_requires_another_confirmation(manager, session):
    # Arrange
    session.state = DialogState.REVIEW
    session.values = {"person": "Тестов Иван", "code": "012"}
    session.message = "Предыдущая сводка"
    manager.agent.provider.request_json.return_value = decision("generate")
    # Act
    manager.handle(session, "Создай документ")
    # Assert
    manager.renderer.render.assert_not_called()
    assert session.state == DialogState.REVIEW
    assert "Тестов Иван" in session.message and "012" in session.message


def test_restore_last_step_returns_to_missing_field(manager, session):
    # Arrange
    session.values = {"person": "Тестов Иван", "code": "012"}
    session.changes = [{"person": "Тестов Пётр", "code": None}]
    manager.agent.provider.request_json.return_value = decision("restore")
    # Act
    manager.handle(session, "Отмени последнее изменение")
    # Assert
    assert session.values == {"person": "Тестов Пётр"}
    assert session.state == DialogState.COLLECTING_DATA and "Код" in session.message
