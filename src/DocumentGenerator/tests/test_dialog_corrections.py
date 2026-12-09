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
        "fields": [{"key": "person", "label": "ФИО", "type": "string", "question": "Укажи ФИО."},
                   {"key": "code", "label": "Код", "type": "string", "question": "Укажи код.", "constraints": {"pattern": "[0-9]{3}"}}],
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
    return {
        "action": action, "updates": {}, "replacements": [], "restore_fields": [], "reply": "",
        "question_key": "person", "reply_state": "COLLECTING_DATA", **fields,
    }


@pytest.mark.parametrize(("action", "state"), [("accept_template", DialogState.COLLECTING_DATA),
                                              ("cancel", DialogState.CANCELLED)])
def test_answer_to_offer(manager, session, action, state):
    # Arrange
    session.state = DialogState.AWAITING_TEMPLATE_CONFIRMATION
    session.initial_messages = ["хочу анкету, код 012"]
    manager.agent.provider.request_json.return_value = decision(
        action, reply="Оформление отменено.", document_request="хочу анкету", updates={"code": "012"} if action == "accept_template" else {})
    # Act
    manager.handle(session, "да" if action == "accept_template" else "нет")
    # Assert
    assert session.state == state
    assert session.values == ({"code": "012"} if action == "accept_template" else {})
    assert "одним сообщением" not in session.message
    manager.registry.get.assert_called_once_with("form")
    manager.agent.provider.request_json.assert_called_once()


def test_offers_bulk_fill_in_template_order_after_confirmation(manager, session):
    # Arrange
    session.state = DialogState.AWAITING_TEMPLATE_CONFIRMATION
    manager.agent.provider.request_json.return_value = decision("accept_template", reply="Укажи ФИО.")

    # Act
    manager.handle(session, "да")

    # Assert
    assert session.state == DialogState.COLLECTING_DATA
    assert "одним сообщением" in session.message
    assert "- ФИО\n- Код" in session.message
    assert session.message.endswith("Укажи ФИО.")
    manager.agent.provider.request_json.assert_called_once()


def test_request_cannot_be_used_as_field(manager, session):
    # Arrange
    session.state = DialogState.AWAITING_TEMPLATE_CONFIRMATION
    session.initial_messages = ["хочу оформить анкету"]
    manager.agent.provider.request_json.return_value = decision("accept_template", document_request=session.initial_messages[0],
                                                                updates={"person": session.initial_messages[0]})
    # Act & Assert
    with pytest.raises(ProviderError):
        manager.handle(session, "да")
    assert session.values == {} and session.state == DialogState.AWAITING_TEMPLATE_CONFIRMATION


def test_several_fields_then_confirm_latest_summary(manager, session):
    # Arrange
    manager.agent.provider.request_json.side_effect = [
        decision("update", updates={"person": "Тестов Иван", "code": "012"},
                 reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"),
        decision("update", updates={"person": "Тестов Пётр"},
                 reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"),
        decision("generate", reply="Готово.", reply_state="GENERATED"),
    ]
    # Act
    manager.handle(session, "Тестов Иван, 012")
    manager.handle(session, "Запиши ФИО целиком: Тестов Пётр")
    # Assert
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION and "Тестов Пётр" in session.message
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
        decision("update", replacements=[{"key": "person", "old": "Иван", "new": "Пётр"}], reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"),
        decision("restore", restore_fields=["person"], reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"),
    ]
    # Act
    manager.handle(session, "Поменяй только имя на Пётр", revise=True)
    # Assert
    assert session.values["person"] == "Иванов Пётр Сергеевич"
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    # Act
    manager.handle(session, "Верни имя как было")
    # Assert
    assert session.values == {"person": "Иванов Иван Сергеевич", "code": "012"}
    assert not session.changes
    manager.renderer.render.assert_not_called()


@pytest.mark.parametrize(("response", "message", "notice"), [
    (decision("reply", reply="Код состоит из трёх цифр."), "Что за код?", "трёх цифр"),
    (decision("update", updates={"code": "абв"}), "абв", "формату"),
    (decision("generate"), "Создавай", "Укажи ФИО"),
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

def test_confirmation_does_not_depend_on_summary_wording(manager, session):
    # Arrange
    session.state = DialogState.AWAITING_GENERATION_CONFIRMATION
    session.values = {"person": "Тестов Иван", "code": "012"}
    session.message = "Проверь данные и подтверди."
    manager.agent.provider.request_json.return_value = decision("generate", reply="Заявление готово.", reply_state="GENERATED")
    manager.renderer.render.return_value = b"docx"
    # Act
    document = manager.handle(session, "Создай документ")
    # Assert
    assert document == ("Анкета", b"docx")
    assert session.state == DialogState.GENERATED
    assert session.message == "Заявление готово."


def test_restore_last_step_returns_to_missing_field(manager, session):
    # Arrange
    session.values = {"person": "Тестов Иван", "code": "012"}
    session.changes = [{"person": "Тестов Пётр", "code": None}]
    manager.agent.provider.request_json.return_value = decision("restore", question_key="code", reply="Укажи код.")
    # Act
    manager.handle(session, "Отмени последнее изменение")
    # Assert
    assert session.values == {"person": "Тестов Пётр"}
    assert session.state == DialogState.COLLECTING_DATA and "код" in session.message


def test_normalized_values_require_grounded_quotes(manager, session, template):
    # Arrange
    fields = [
        {"key": "count", "type": "integer"},
        {"key": "accepted", "type": "choice", "options": ["да", "нет"]},
        {"key": "delivery", "type": "choice", "options": ["Самовывоз"]},
    ]
    template = DocumentTemplate.model_validate({
        "id": template.id, "title": template.title, "description": template.description, "fields": fields,
    })
    manager.registry.get.return_value = template
    response = decision(
        "update", updates={"count": 2, "accepted": "да", "delivery": "Самовывоз"},
        evidence={"count": "две копии", "accepted": "согласен", "delivery": "заберу сам"},
        reply="Сверь данные.\n{{fields}}\nПодтверждаешь?", reply_state="AWAITING_GENERATION_CONFIRMATION",
    )
    manager.agent.provider.request_json.return_value = response

    # Act
    manager.handle(session, "две копии, согласен, заберу сам")

    # Assert
    assert session.values == {"count": 2, "accepted": "да", "delivery": "Самовывоз"}
    assert session.message.startswith("Сверь данные.")
    assert "**count**: 2" in session.message
    manager.agent.provider.request_json.assert_called_once()


def test_rejected_update_disregards_model_summary(manager, session):
    # Arrange
    manager.agent.provider.request_json.return_value = decision(
        "update", updates={"person": "Тестов Иван", "code": "абв"},
        reply="Все поля готовы.\n{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION",
    )

    # Act
    manager.handle(session, "Тестов Иван, абв")

    # Assert
    assert session.state == DialogState.COLLECTING_DATA
    assert session.values == {"person": "Тестов Иван"}
    assert "Укажи код." in session.message
    assert "Все поля готовы" not in session.message
    manager.agent.provider.request_json.assert_called_once()


def test_normalized_integer_without_quote_is_rejected(manager, session, template):
    # Arrange
    manager.registry.get.return_value = DocumentTemplate.model_validate({
        "id": template.id, "title": template.title, "description": template.description,
        "fields": [{"key": "count", "type": "integer"}],
    })
    manager.agent.provider.request_json.return_value = decision("update", updates={"count": 2})

    # Act & Assert
    with pytest.raises(ProviderError):
        manager.handle(session, "Сколько можно указать?")
    assert session.values == {}
