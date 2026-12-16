import json
from datetime import date
from unittest.mock import Mock

import pytest
from llm.volgatech import VolgatechError

from document_generator import DocumentGenerator
from document_generator.form_filling import messages
from document_generator.form_filling.action_handlers import RestoreHandler, UpdateHandler, cancel_document
from document_generator.form_filling.form_replies import build_form_reply, build_summary_reply
from document_generator.form_filling.models import DialogDecision
from document_generator.form_filling.models import DialogSession, DialogState
from document_generator.instructions.form_filling import FORM_FILLING_INSTRUCTION
from document_generator.errors import DocumentError, ProviderError
from document_generator.form_filling.template_selector import TemplateSelection
from template_contracts.template_models import DocumentTemplate


@pytest.fixture
def template():
    return DocumentTemplate.model_validate({
        "id": "form", "title": "Анкета", "description": "Бланк",
        "fields": [{"key": "person", "profile_key": "full_name", "label": "ФИО", "type": "string", "question": "Укажи ФИО."},
                   {"key": "code", "profile_key": "room_number", "label": "Код", "type": "string", "question": "Укажи код.", "constraints": {"pattern": "[0-9]{3}"}}],
    })


@pytest.fixture
def template_repository(template):
    template_repository = Mock()
    template_repository.get.return_value = template
    return template_repository


@pytest.fixture
def request_json():
    return Mock()


@pytest.fixture
def renderer():
    return Mock()


@pytest.fixture
def template_selector():
    return Mock()


@pytest.fixture
def generator(template_repository, template_selector, request_json, renderer, monkeypatch):
    generator = DocumentGenerator(Mock(request_json=request_json))
    monkeypatch.setattr(generator, "template_repository", template_repository)
    monkeypatch.setattr(generator, "_template_selector", template_selector)
    monkeypatch.setattr(generator, "_renderer", renderer)
    return generator


@pytest.fixture
def session():
    return DialogSession(state=DialogState.COLLECTING_DATA, template_id="form", message="Укажи ФИО.")


def decision(action, **fields):
    return {
        "action": action, "updates": {}, "replacements": [], "restore_fields": [], "reply": "",
        "question_key": "person", "reply_state": "COLLECTING_DATA", **fields,
    }


def test_form_context_sent_to_llm_preserves_json_contract(generator, request_json, template, session):
    session.values = {"code": "012"}
    session.recent_messages = ["Укажи код."]
    session.changes = [{"code": "001"}, {"code": None}]
    request_json.return_value = decision("reply")
    message = "Как указать ФИО?"
    expected_context = {
        "document": template.title,
        "state": "COLLECTING_DATA",
        "today": date.today().isoformat(),
        "fields": [field.model_dump(mode="json") for field in template.fields],
        "values": {"code": "012"},
        "missing": ["person"],
        "current_question": "Укажи ФИО.",
        "recent_messages": ["Укажи код."],
        "changes": [{"code": None}],
        "message": message,
    }

    generator.process_message(session, message)

    request_json.assert_called_once()
    instruction, payload, schema = request_json.call_args.args
    assert instruction == FORM_FILLING_INSTRUCTION
    assert json.loads(payload) == expected_context
    assert schema == DialogDecision.model_json_schema()


def test_build_form_reply_returns_question_without_changing_session(template, session):
    # Arrange
    session.message = "Предыдущий ответ."
    form_decision = DialogDecision.model_validate(decision("reply", reply="Как тебя зовут?"))

    # Act
    reply = build_form_reply(session, template, form_decision, [template.fields[0]], [])

    # Assert
    assert reply == "Как тебя зовут?"
    assert session.message == "Предыдущий ответ."


def test_summary_preserves_quotes_and_escapes_markdown_in_saved_values(template, session):
    # Arrange
    session.values = {"person": "O'Connor 'отдел' «Кадры» [1] <код> _текст_"}

    # Act
    reply = build_summary_reply("", template, session)

    # Assert
    assert r"**ФИО**: O'Connor 'отдел' «Кадры» \[1\] \<код\> \_текст\_" in reply


def test_selected_template_immediately_asks_for_missing_fields(generator, template_selector, request_json):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")

    document = generator.process_message(session, "Хочу заполнить анкету")

    assert document is None
    assert session.state == DialogState.COLLECTING_DATA
    assert session.template_id == "form"
    assert session.message.startswith("Заполняем `Анкета`.")
    assert session.message.endswith("Укажи ФИО.")
    assert session.recent_messages == ["Хочу заполнить анкету", session.message]
    request_json.assert_not_called()


def test_start_uses_only_valid_profile_values_for_this_template(generator, template_selector, request_json):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")

    generator.process_message(session, "Хочу анкету, Иван, 012",
                              profile={"full_name": "Пётр", "room_number": "abc", "phone": "123"})

    assert session.values == {"person": "Пётр"}
    assert session.message == "Заполняем `Анкета`.\n\nУкажи код."
    request_json.assert_not_called()


def test_complete_profile_still_requires_confirmation(generator, template_selector, request_json, renderer):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")
    generator.process_message(session, "Хочу анкету", profile={"full_name": "Иван", "room_number": "012"})

    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    assert "**ФИО**: Иван" in session.message and "**Код**: 012" in session.message
    renderer.render.assert_not_called()

    request_json.return_value = decision("generate", reply_state="GENERATED")
    renderer.render.return_value = b"docx"
    generator.process_message(session, "да")
    renderer.render.assert_called_once_with(generator.template_repository.get.return_value, session.values)
    assert "Иван" not in request_json.call_args.args[1]


def test_choice_buttons_follow_missing_fields_without_model(generator, template_selector, request_json):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")
    generator.template_repository.get.return_value = DocumentTemplate.model_validate({
        "id": "form", "title": "Анкета", "description": "Бланк",
        "fields": [
            {"key": "group", "profile_key": "group", "type": "string"},
            {"key": "purpose", "type": "choice", "options": ["А", "Б"]},
            {"key": "method", "type": "choice", "options": ["Лично", "Почтой"]},
        ],
    })

    generator.process_message(session, "Анкета", profile={"group": "ПС-43"})
    assert session.options == ["А", "Б"]
    generator.process_message(session, "Б")
    assert session.options == ["Лично", "Почтой"]
    generator.process_message(session, "Лично")

    assert session.options == []
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    assert session.values == {"group": "ПС-43", "purpose": "Б", "method": "Лично"}
    request_json.assert_not_called()


def test_unknown_template_asks_for_clarification(generator, template_selector, template_repository):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection(None, reply="Какой документ нужен?")

    generator.process_message(session, "Нужен документ")

    assert session.state == DialogState.AWAITING_DOCUMENT
    assert session.message == "Какой документ нужен?"
    template_repository.get.assert_not_called()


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


def test_several_fields_then_confirm_latest_summary(generator, renderer, template_repository, request_json, session):
    # Arrange
    request_json.side_effect = [
        decision("update", updates={"person": "Тестов Иван"}),
        decision("update", updates={"code": "012"},
                 reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"),
        decision("update", updates={"person": "Тестов Пётр"},
                 reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"),
        decision("generate", reply="Готово.", reply_state="GENERATED"),
    ]
    # Act
    generator.process_message(session, "Тестов Иван")
    generator.process_message(session, "012")
    generator.process_message(session, "Запиши ФИО целиком: Тестов Пётр")
    # Assert
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION and "Тестов Пётр" in session.message
    renderer.render.assert_not_called()
    # Act
    generator.process_message(session, "Всё правильно, создавай")
    # Assert
    assert session.state == DialogState.GENERATED
    renderer.render.assert_called_once_with(template_repository.get.return_value, {"person": "Тестов Пётр", "code": "012"})
    assert request_json.call_count == 4


def test_partial_revision_and_restore(generator, renderer, request_json, session):
    # Arrange
    session.state = DialogState.GENERATED
    session.values = {"person": "Иванов Иван Сергеевич", "code": "012"}
    request_json.side_effect = [
        decision("update", replacements=[{"key": "person", "old": "Иван", "new": "Пётр"}], reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"),
        decision("restore", restore_fields=["person"], reply="{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION"),
    ]
    # Act
    generator.process_message(session, "Поменяй только имя на Пётр", revise=True)
    # Assert
    assert session.values["person"] == "Иванов Пётр Сергеевич"
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    # Act
    generator.process_message(session, "Верни имя как было")
    # Assert
    assert session.values == {"person": "Иванов Иван Сергеевич", "code": "012"}
    assert not session.changes
    renderer.render.assert_not_called()
    assert request_json.call_count == 2


def test_revision_requires_a_new_confirmation_before_generation(generator, renderer, request_json, session):
    # Arrange
    session.state = DialogState.GENERATED
    session.values = {"person": "Тестов Иван", "code": "012"}
    request_json.return_value = decision("generate", reply="Готово.", reply_state="GENERATED")

    # Act
    document = generator.process_message(session, "Создай заново", revise=True)

    # Assert
    assert document is None
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    assert "Тестов Иван" in session.message
    renderer.render.assert_not_called()
    request_json.assert_called_once()


def test_generation_confirmation_with_missing_field_returns_to_collection(
    generator, renderer, request_json, session
):
    # Arrange
    session.state = DialogState.AWAITING_GENERATION_CONFIRMATION
    session.values = {"person": "Тестов Иван"}
    request_json.return_value = decision("generate", reply="Готово.", reply_state="GENERATED")

    # Act
    document = generator.process_message(session, "Создавай")

    # Assert
    assert document is None
    assert session.state == DialogState.COLLECTING_DATA
    assert session.message == "Укажи код."
    renderer.render.assert_not_called()
    request_json.assert_called_once()


@pytest.mark.parametrize(("response", "message", "notice"), [
    (decision("reply", reply="Код состоит из трёх цифр."), "Что за код?", "трёх цифр"),
    (decision("update", updates={"code": "абв"}), "абв", "формату"),
    (decision("generate"), "Создавай", "Укажи ФИО"),
])
def test_unfinished_form_waits_for_data(generator, renderer, request_json, session, response, message, notice):
    # Arrange
    request_json.return_value = response
    # Act
    generator.process_message(session, message)
    # Assert
    assert session.state == DialogState.COLLECTING_DATA and session.values == {}
    assert notice in session.message
    renderer.render.assert_not_called()


@pytest.mark.parametrize(("response", "expected_message"), [
    ({"action": "unexpected"}, "Не удалось разобрать ответ модели. Пожалуйста, повторите сообщение."),
    (decision("update", updates={"unknown": "012", "code": "012"}), messages.UNVERIFIED_UPDATE),
    (decision("update", updates={"person": "Выдумано", "code": "012"}), messages.UNVERIFIED_UPDATE),
    (decision("generate", updates={"code": "012"}), "Не удалось разобрать ответ модели. Пожалуйста, повторите сообщение."),
    (decision("update", replacements=[{"key": "person", "old": "Иван", "new": "012"}]),
     "Не удалось однозначно определить заменяемую часть поля."),
    (VolgatechError("Модель недоступна"), "Модель недоступна"),
])
def test_failed_revision_preserves_generated_form(generator, renderer, request_json, session, response, expected_message):
    # Arrange
    session.state = DialogState.GENERATED
    session.values = {"person": "Иван Иван", "code": "123"}
    provider = request_json
    if isinstance(response, Exception):
        provider.side_effect = response
    else:
        provider.return_value = response
    # Act
    document = generator.process_message(session, "Замени на 012", revise=True)

    # Assert
    assert document is None
    assert session.message == expected_message
    assert session.values == {"person": "Иван Иван", "code": "123"}
    assert session.state == DialogState.GENERATED and not session.changes
    renderer.render.assert_not_called()

def test_confirmation_does_not_depend_on_summary_wording(generator, renderer, request_json, session):
    # Arrange
    session.state = DialogState.AWAITING_GENERATION_CONFIRMATION
    session.values = {"person": "Тестов Иван", "code": "012"}
    session.message = "Проверь данные и подтверди."
    request_json.return_value = decision("generate", reply="Заявление готово.", reply_state="GENERATED")
    renderer.render.return_value = b"docx"
    # Act
    document = generator.process_message(session, "Создай документ")
    # Assert
    assert document == ("Анкета", b"docx")
    assert session.state == DialogState.GENERATED
    assert session.message == "Заявление готово."
    assert session.recent_messages == ["Создай документ", "Заявление готово."]
    request_json.assert_called_once()


@pytest.mark.parametrize(("reply", "expected"), [
    ("{{fields}}\n\nФайл готов.", "Файл готов."),
    ("{{fields}} Файл готов.", "Файл готов."),
    ("`{{fields}}`\n\nФайл готов.", "Файл готов."),
    ("{{fields}}", messages.DOCUMENT_GENERATED),
])
def test_generated_reply_excludes_summary_marker(generator, renderer, request_json, session, reply, expected):
    session.state = DialogState.AWAITING_GENERATION_CONFIRMATION
    session.values = {"person": "Тестов Иван", "code": "012"}
    request_json.return_value = decision("generate", reply=reply, reply_state="GENERATED")
    renderer.render.return_value = b"docx"

    document = generator.process_message(session, "Да")

    assert document == ("Анкета", b"docx")
    assert session.message == expected
    assert session.recent_messages == ["Да", expected]


def test_failed_render_keeps_generation_confirmation(generator, renderer, request_json, session):
    # Arrange
    session.state = DialogState.AWAITING_GENERATION_CONFIRMATION
    session.values = {"person": "Тестов Иван", "code": "012"}
    session.recent_messages = ["Проверь данные и подтверди."]
    request_json.return_value = decision("generate", reply="Готово.", reply_state="GENERATED")
    renderer.render.side_effect = DocumentError("Не удалось создать DOCX.")

    # Act
    document = generator.process_message(session, "Создай документ")

    # Assert
    assert document is None
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    assert session.values == {"person": "Тестов Иван", "code": "012"}
    assert session.message == "Не удалось создать DOCX."
    assert session.recent_messages == ["Проверь данные и подтверди."]
    renderer.render.assert_called_once()
    request_json.assert_called_once()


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
    errors = UpdateHandler.update_fields(session, template, update, "Тестов Пётр, код 012")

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
        UpdateHandler.update_fields(session, template, update, "Замени фамилию на Соколовский")

    assert session.values == {"person": "Тестов Иван"}
    assert session.changes == []


def test_restore_rejects_unknown_key_before_changing_values(template, session):
    # Arrange
    session.values = {"code": "012"}
    session.changes = [{"code": "123"}]

    # Act & Assert
    with pytest.raises(ProviderError, match="Модель предложила восстановить неизвестное поле."):
        RestoreHandler.restore_fields(session, template, ["code", "unknown"])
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


def test_normalized_values_require_grounded_quotes(generator, template_repository, request_json, session, template):
    # Arrange
    fields = [
        {"key": "count", "type": "integer"},
        {"key": "accepted", "type": "choice", "options": ["да", "нет"]},
        {"key": "delivery", "type": "choice", "options": ["Самовывоз"]},
    ]
    template = DocumentTemplate.model_validate({
        "id": template.id, "title": template.title, "description": template.description, "fields": fields,
    })
    template_repository.get.return_value = template
    response = decision(
        "update", updates={"count": 2},
        evidence={"count": "две копии"},
        reply="Сверь данные.\n{{fields}}\nПодтверждаешь?", reply_state="AWAITING_GENERATION_CONFIRMATION",
    )
    request_json.return_value = response

    # Act
    generator.process_message(session, "две копии")
    generator.process_message(session, "да")
    generator.process_message(session, "Самовывоз")

    # Assert
    assert session.values == {"count": 2, "accepted": "да", "delivery": "Самовывоз"}
    assert "**count**: 2" in session.message
    request_json.assert_called_once()


def test_bulk_update_cannot_fill_multiple_fields(generator, request_json, session):
    # Arrange
    request_json.return_value = decision(
        "update", updates={"person": "Тестов Иван", "code": "абв"},
        reply="Все поля готовы.\n{{fields}}", reply_state="AWAITING_GENERATION_CONFIRMATION",
    )

    # Act
    generator.process_message(session, "Тестов Иван, абв")

    # Assert
    assert session.state == DialogState.COLLECTING_DATA
    assert session.values == {}
    assert "Укажи ФИО." in session.message
    assert "Все поля готовы" not in session.message
    request_json.assert_called_once()


def test_normalized_integer_without_quote_is_rejected(generator, template_repository, request_json, session, template):
    # Arrange
    template_repository.get.return_value = DocumentTemplate.model_validate({
        "id": template.id, "title": template.title, "description": template.description,
        "fields": [{"key": "count", "type": "integer"}],
    })
    request_json.return_value = decision("update", updates={"count": 2})

    # Act
    document = generator.process_message(session, "Сколько можно указать?")

    # Assert
    assert document is None
    assert session.message == messages.UNVERIFIED_UPDATE
    assert session.values == {}


def test_profile_values_cannot_be_overwritten_by_model(generator, template_selector, request_json):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")
    generator.process_message(session, "Анкета", profile={"full_name": "Пётр"})
    request_json.return_value = decision("update", updates={"person": "Иван"})

    generator.process_message(session, "Иван")

    assert session.values == {"person": "Пётр"}
    assert "Укажи код." in session.message
    assert "Пётр" not in request_json.call_args.args[1]


def test_explicit_date_and_confirmation_validate_before_rendering(generator, template_selector, request_json, renderer):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")
    generator.template_repository.get.return_value = DocumentTemplate.model_validate({
        "id": "form", "title": "Анкета", "description": "Бланк",
        "fields": [{"key": "date", "type": "date"}],
    })
    renderer.render.return_value = b"docx"
    generator.process_message(session, "Анкета")

    generator.process_message(session, "31.02.2027")
    assert session.state == DialogState.COLLECTING_DATA
    assert not session.values
    generator.process_message(session, "2027-03-01")
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    renderer.render.assert_not_called()
    assert generator.process_message(session, "Подтверждаю", confirm=True) == ("Анкета", b"docx")
    assert session.values == {"date": "01.03.2027"}
    request_json.assert_not_called()


@pytest.mark.parametrize("answer", ["очная", "очно-заочная", "заочная"])
def test_study_choice_advances_to_course_without_model(generator, template_selector, request_json, answer):
    study_form = {"key": "study_form", "label": "Форма обучения", "type": "choice",
                  "options": ["очная", "очно-заочная", "заочная"]}

    generator.template_repository.get.return_value = DocumentTemplate.model_validate({
        "id": "change_fio", "title": "Изменение ФИО", "description": "Заявление",
        "fields": [study_form, {"key": "course", "label": "Курс", "type": "integer"}],
    })
    template_selector.select_template.return_value = TemplateSelection("change_fio")
    session = DialogSession()
    generator.process_message(session, "Изменение ФИО")
    assert session.options == ["очная", "очно-заочная", "заочная"]

    generator.process_message(session, answer)

    assert session.values == {"study_form": answer}
    assert session.options == []
    assert "Курс" in session.message
    request_json.assert_not_called()

def test_matching_field_key_does_not_enable_autofill(generator, template_selector, request_json):
    generator.template_repository.get.return_value = DocumentTemplate.model_validate({
        "id": "form", "title": "Анкета", "description": "Бланк",
        "fields": [{"key": "email", "type": "string", "label": "Контактная почта"}],
    })
    template_selector.select_template.return_value = TemplateSelection("form")
    session = DialogSession()

    generator.process_message(session, "Анкета", profile={"email": "student@example.org"})

    assert not session.values
    assert session.state == DialogState.COLLECTING_DATA
    request_json.assert_not_called()
