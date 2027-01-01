from dataclasses import dataclass

import pytest
from document_generator.errors import DocumentError, ProviderError
from document_generator.form_filling import messages
from document_generator.form_filling.action_handlers import FieldRestoreHandler, FieldUpdateHandler, cancel_document
from document_generator.form_filling.models import DialogDecision, DialogSession, DialogState
from form_decisions import decision
from llm.exceptions import VolgatechError


@pytest.mark.parametrize("state", [DialogState.GENERATED, DialogState.CANCELLED])
def test_completed_dialog_ignores_regular_message(generator, request_json, state):
    # Arrange
    session = DialogSession(state=state, recent_messages=["Предыдущая реплика"])

    # Act
    document = generator.process_message(session, "Продолжай")

    # Assert
    assert document is None
    assert session.state == state
    assert session.recent_messages == ["Предыдущая реплика"]
    request_json.assert_not_called()


def test_manual_retry_renders_the_latest_corrections(
    generator, renderer, template_catalog_client, request_json, session
):
    # Arrange
    request_json.side_effect = [
        decision("update", updates={"person": "Тестов Иван"}),
        decision("update", updates={"code": "012"}, reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"),
        decision(
            "update",
            updates={"person": "Тестов Пётр"},
            reply="{{fields}}",
            reply_state="AWAITING_GENERATION_CONFIRMATION",
        ),
    ]
    # Act
    generator.process_message(session, "Тестов Иван")
    generator.process_message(session, "012")
    generator.process_message(session, "Запиши ФИО целиком: Тестов Пётр")
    # Assert
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION and "Тестов Пётр" in session.message
    renderer.render.assert_not_called()
    # Act
    generator.process_message(session, "Всё правильно, создавай", confirm=True)
    # Assert
    assert session.state == DialogState.GENERATED
    renderer.render.assert_called_once_with(
        template_catalog_client.get_template.return_value, {"person": "Тестов Пётр", "code": "012"}
    )
    assert request_json.call_count == 3


def test_partial_revision_and_restore(generator, renderer, request_json, aid_session):
    request_json.side_effect = [
        decision(
            "update",
            replacements=[{"key": "reason", "old": "лечения", "new": "проживания"}],
            reply="{{fields}}",
            reply_state="AWAITING_GENERATION_CONFIRMATION",
        ),
        decision(
            "restore", restore_fields=["reason"], reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"
        ),
    ]

    generator.process_message(aid_session, "В причине обращения замени «лечения» на «проживания»", revise=True)
    assert aid_session.values["reason"] == "оплата проживания"
    assert aid_session.state == DialogState.AWAITING_GENERATION_CONFIRMATION

    generator.process_message(aid_session, "Верни прежнюю причину обращения")
    assert aid_session.values == {"person": "Тестов Иван Иванович", "reason": "оплата лечения"}
    assert not aid_session.changes
    renderer.render.assert_not_called()
    assert request_json.call_count == 2


def test_generate_action_without_revision_does_not_duplicate_file(generator, renderer, request_json, session):
    # Arrange
    session.state = DialogState.GENERATED
    session.values = {"person": "Тестов Иван", "code": "012"}
    request_json.return_value = decision("generate", reply="Готово.", reply_state="GENERATED")

    # Act
    document = generator.process_message(session, "Создай заново", revise=True)

    # Assert
    assert document is None
    assert session.state == DialogState.GENERATED
    assert "Тестов Иван" not in session.message
    assert session.message and not session.ready_to_render
    renderer.render.assert_not_called()
    request_json.assert_called_once()


def test_generation_confirmation_with_missing_field_returns_to_collection(generator, renderer, request_json, session):
    # Arrange
    session.state = DialogState.AWAITING_GENERATION_CONFIRMATION
    session.values = {"person": "Тестов Иван"}
    request_json.return_value = decision("generate", reply="Готово.", reply_state="GENERATED")

    # Act
    document = generator.process_message(session, "Создавай")

    # Assert
    assert document is None
    assert session.state == DialogState.COLLECTING_DATA
    assert session.message == "**Код**\nУкажи код\\."
    renderer.render.assert_not_called()
    request_json.assert_called_once()


@dataclass(frozen=True)
class IncompleteFormScenario:
    response: dict[str, object]
    message: str
    notice: str


@pytest.mark.parametrize(
    "scenario",
    [
        IncompleteFormScenario(decision("reply", reply="Код состоит из трёх цифр."), "Что за код?", "трёх цифр"),
        IncompleteFormScenario(decision("update", updates={"code": "абв"}), "абв", "формату"),
        IncompleteFormScenario(decision("generate"), "Создавай", "**ФИО**"),
    ],
)
def test_unfinished_form_waits_for_data(generator, renderer, request_json, session, scenario: IncompleteFormScenario):
    # Arrange
    request_json.return_value = scenario.response
    # Act
    generator.process_message(session, scenario.message)
    # Assert
    assert session.state == DialogState.COLLECTING_DATA and session.values == {}
    assert scenario.notice in session.message
    renderer.render.assert_not_called()


@dataclass(frozen=True)
class RevisionFailure:
    response: dict[str, object] | VolgatechError
    expected_message: str


@pytest.mark.parametrize(
    "failure",
    [
        RevisionFailure(
            {"action": "unexpected"}, "Не удалось разобрать ответ модели. Пожалуйста, повторите сообщение."
        ),
        RevisionFailure(decision("update", updates={"unknown": "012", "code": "012"}), messages.UNVERIFIED_UPDATE),
        RevisionFailure(decision("update", updates={"person": "Выдумано", "code": "012"}), messages.UNVERIFIED_UPDATE),
        RevisionFailure(
            decision("generate", updates={"code": "012"}),
            "Не удалось разобрать ответ модели. Пожалуйста, повторите сообщение.",
        ),
        RevisionFailure(
            decision("update", replacements=[{"key": "person", "old": "Иван", "new": "012"}]),
            "Не удалось однозначно определить заменяемую часть поля.",
        ),
        RevisionFailure(VolgatechError("Модель недоступна"), "Модель недоступна"),
    ],
)
def test_failed_revision_preserves_generated_form(generator, renderer, request_json, session, failure: RevisionFailure):
    # Arrange
    session.state = DialogState.GENERATED
    session.values = {"person": "Иван Иван", "code": "123"}
    if isinstance(failure.response, Exception):
        request_json.side_effect = failure.response
    else:
        request_json.return_value = failure.response
    # Act
    document = generator.process_message(session, "Замени на 012", revise=True)

    # Assert
    assert document is None
    assert session.message == failure.expected_message
    assert session.values == {"person": "Иван Иван", "code": "123"}
    assert session.state == DialogState.GENERATED and not session.changes
    renderer.render.assert_not_called()


def test_model_cannot_trigger_retry_for_failed_render(generator, renderer, request_json, session):
    session.state = DialogState.AWAITING_GENERATION_CONFIRMATION
    session.values = {"person": "Тестов Иван", "code": "012"}
    request_json.return_value = decision("generate", reply_state="GENERATED")

    assert generator.process_message(session, "Я пока не подтверждаю") is None
    renderer.render.assert_not_called()
    generator.template_catalog_client.get_template.assert_not_called()
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION

    renderer.render.return_value = b"docx"
    assert generator.process_message(session, "Создать документ", confirm=True) == ("Анкета", b"docx")
    generator.template_catalog_client.get_template.assert_called_once_with("form")
    request_json.assert_called_once()


def test_failed_render_keeps_generation_confirmation(generator, renderer, request_json, session):
    # Arrange
    session.state = DialogState.AWAITING_GENERATION_CONFIRMATION
    session.values = {"person": "Тестов Иван", "code": "012"}
    session.recent_messages = ["Проверь данные и подтверди."]
    request_json.return_value = decision("generate", reply="Готово.", reply_state="GENERATED")
    renderer.render.side_effect = DocumentError("Не удалось создать DOCX.")

    # Act
    document = generator.process_message(session, "Создай документ", confirm=True)

    # Assert
    assert document is None
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    assert session.values == {"person": "Тестов Иван", "code": "012"}
    assert session.message == "Не удалось создать DOCX."
    assert session.recent_messages == ["Проверь данные и подтверди."]
    renderer.render.assert_called_once()
    request_json.assert_not_called()


def test_restore_last_step_returns_to_missing_field(generator, request_json, session):
    # Arrange
    session.values = {"person": "Тестов Иван", "code": "012"}
    session.changes = [{"person": "Тестов Пётр", "code": None}]
    request_json.return_value = decision("restore", question_key="code", reply="Укажи код.")
    # Act
    generator.process_message(session, "Отмени последнее изменение")
    # Assert
    assert session.values == {"person": "Тестов Пётр"}
    assert session.state == DialogState.COLLECTING_DATA and "код" in session.message


def test_update_records_only_changed_fields(template, session):
    # Arrange
    session.values = {"person": "Тестов Иван", "code": "012"}
    update = DialogDecision.model_validate(decision("update", updates={"person": "Тестов Пётр", "code": "012"}))

    # Act
    errors = FieldUpdateHandler.update_fields(session, template, update, "Тестов Пётр, код 012")

    # Assert
    assert errors == []
    assert session.values == {"person": "Тестов Пётр", "code": "012"}
    assert session.changes == [{"person": "Тестов Иван"}]


def test_replacement_rejects_evidence_inside_another_word(template, session):
    session.values = {"person": "Тестов Иван"}
    update = DialogDecision.model_validate(
        decision("update", replacements=[{"key": "person", "old": "Тестов", "new": "Соколов"}])
    )

    with pytest.raises(ProviderError, match=messages.UNVERIFIED_REPLACEMENT):
        FieldUpdateHandler.update_fields(session, template, update, "Замени фамилию на Соколовский")

    assert session.values == {"person": "Тестов Иван"}
    assert session.changes == []


def test_restore_rejects_unknown_key_before_changing_values(template, session):
    # Arrange
    session.values = {"code": "012"}
    session.changes = [{"code": "123"}]

    # Act & Assert
    with pytest.raises(ProviderError, match=r"Модель предложила восстановить неизвестное поле\."):
        FieldRestoreHandler.restore_fields(session, template, ["code", "unknown"])
    assert session.values == {"code": "012"}
    assert session.changes == [{"code": "123"}]


def test_cancel_action_clears_draft_and_history(session):
    # Arrange
    session.values = {"code": "012"}
    session.recent_messages = ["Укажи код."]
    session.changes = [{"code": None}]
    cancellation = DialogDecision.model_validate(
        decision("cancel", reply="Оформление отменено.", reply_state=DialogState.CANCELLED)
    )

    # Act
    cancel_document(session, cancellation)

    # Assert
    assert session.state == DialogState.CANCELLED
    assert session.template_id is None
    assert session.message == "Оформление отменено."
    assert session.values == {}
    assert session.recent_messages == session.changes == []


def test_aid_revision_changes_only_reason(generator, renderer, request_json, aid_template, aid_session):
    request_json.return_value = decision(
        "update",
        updates={"reason": "покупка лекарств"},
        reply="{{fields}}",
        reply_state="AWAITING_GENERATION_CONFIRMATION",
    )

    generator.process_message(aid_session, "Смени причину обращения на «покупка лекарств»", revise=True)

    expected = {"person": "Тестов Иван Иванович", "reason": "покупка лекарств"}
    assert aid_session.values == expected
    assert aid_session.changes == [{"reason": "оплата лечения"}]
    assert aid_session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    renderer.render.assert_not_called()
    generator.process_message(aid_session, "Создать документ", confirm=True)
    renderer.render.assert_called_once_with(aid_template, expected)


def test_unchanged_revision_never_exposes_summary_or_reopens_generation(
    generator, renderer, request_json, feedback, aid_session
):
    request_json.return_value = decision("reply", reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION")
    feedback.side_effect = None
    feedback.return_value = {"reply": "Изменения не внесены."}

    document = generator.process_message(aid_session, "Оставь прежнюю причину обращения", revise=True)

    assert document is None and not aid_session.ready_to_render
    assert aid_session.state == DialogState.GENERATED
    assert aid_session.values == {"person": "Тестов Иван Иванович", "reason": "оплата лечения"}
    assert aid_session.message == "Изменения не внесены."
    assert "Иван" not in feedback.call_args.args[1]
    renderer.render.assert_not_called()


def test_missing_template_blocks_render_before_catalog_request(generator, template_catalog_client):
    session = DialogSession(state=DialogState.AWAITING_GENERATION_CONFIRMATION)
    session.ready_to_render = True

    assert generator.render_completed_form(session) is None
    assert session.message
    template_catalog_client.get_template.assert_not_called()
