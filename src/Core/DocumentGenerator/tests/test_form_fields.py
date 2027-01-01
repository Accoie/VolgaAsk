import json

import pytest
from document_generator.form_filling import messages
from document_generator.form_filling.models import DialogSession, DialogState
from document_generator.form_filling.template_selector import TemplateSelection
from form_decisions import decision
from template_contracts.template_models import DocumentTemplate


def test_interpreter_receives_only_missing_keys_and_the_last_correction(generator, request_json, session):
    session.values = {"code": "012"}
    session.changes = [{"code": "001"}, {"code": None}]
    request_json.return_value = decision("reply")

    generator.process_message(session, "Как указать ФИО?")

    context = json.loads(request_json.call_args.args[1])
    assert context["values"] == {"code": "012"}
    assert context["missing"] == ["person"]
    assert context["changes"] == [{"code": None}]
    assert context["message"] == "Как указать ФИО?"


def test_selected_template_immediately_asks_for_missing_fields(generator, template_selector, request_json):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")

    document = generator.process_message(session, "Хочу заполнить анкету")

    assert document is None
    assert session.state == DialogState.COLLECTING_DATA
    assert session.template_id == "form"
    assert session.message.startswith("### Анкета")
    assert session.message.endswith("**ФИО**\nУкажи ФИО\\.")
    assert session.recent_messages == ["Хочу заполнить анкету", session.message]
    request_json.assert_not_called()


def test_start_uses_only_valid_profile_values_for_this_template(generator, template_selector, request_json):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")

    generator.process_message(
        session, "Хочу анкету, Иван, 012", profile={"full_name": "Пётр", "room_number": "abc", "phone": "123"}
    )

    assert session.values == {"person": "Пётр"}
    assert "**Код**" in session.message
    request_json.assert_not_called()


def test_profile_summary_is_excluded_from_revision_context(generator, template_selector, request_json):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")
    generator.process_message(session, "Анкета", profile={"full_name": "Иван", "room_number": "012"})
    request_json.return_value = decision("reply")

    generator.process_message(session, "Поясните данные")

    context = json.loads(request_json.call_args.args[1])
    assert context["values"] == {}
    assert context["recent_messages"] == []
    assert "Иван" not in request_json.call_args.args[1]


def test_choice_buttons_follow_missing_fields_without_interpretation(generator, template_selector, request_json):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")
    generator.template_catalog_client.get_template_metadata.return_value = DocumentTemplate.model_validate(
        {
            "id": "form",
            "title": "Анкета",
            "description": "Бланк",
            "fields": [
                {"key": "group", "profile_key": "group", "type": "string"},
                {"key": "purpose", "type": "choice", "options": ["А", "Б"]},
                {"key": "method", "type": "choice", "options": ["Лично", "Почтой"]},
            ],
        }
    )

    generator.process_message(session, "Анкета", profile={"group": "ПС-43"})
    assert session.options == ["А", "Б"]
    generator.process_message(session, "Б")
    assert session.options == ["Лично", "Почтой"]
    generator.process_message(session, "Лично")

    assert session.options == []
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    assert session.values == {"group": "ПС-43", "purpose": "Б", "method": "Лично"}
    request_json.assert_not_called()


def test_unknown_template_asks_for_clarification(generator, template_selector, template_catalog_client):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection(None, reply="Какой документ нужен?")

    generator.process_message(session, "Нужен документ")

    assert session.state == DialogState.AWAITING_DOCUMENT
    assert session.message == "Какой документ нужен?"
    template_catalog_client.get_template.assert_not_called()


def test_normalized_values_require_grounded_quotes(generator, template_catalog_client, request_json, session, template):
    # Arrange
    fields = [
        {"key": "count", "type": "integer"},
        {"key": "accepted", "type": "choice", "options": ["да", "нет"]},
        {"key": "delivery", "type": "choice", "options": ["Самовывоз"]},
    ]
    template = DocumentTemplate.model_validate(
        {
            "id": template.id,
            "title": template.title,
            "description": template.description,
            "fields": fields,
        }
    )
    template_catalog_client.get_template_metadata.return_value = template
    response = decision(
        "update",
        updates={"count": 2},
        evidence={"count": "две копии"},
        reply="Сверь данные.\n{{fields}}\nПодтверждаешь?",
        reply_state="AWAITING_GENERATION_CONFIRMATION",
    )
    request_json.return_value = response

    # Act
    generator.process_message(session, "две копии")
    generator.process_message(session, "да")
    generator.process_message(session, "Самовывоз")

    # Assert
    assert session.values == {"count": 2, "accepted": "да", "delivery": "Самовывоз"}
    assert session.ready_to_render
    request_json.assert_called_once()


def test_bulk_update_cannot_fill_multiple_fields(generator, request_json, session):
    # Arrange
    request_json.return_value = decision(
        "update",
        updates={"person": "Тестов Иван", "code": "абв"},
        reply="Все поля готовы.\n{{fields}}",
        reply_state="AWAITING_GENERATION_CONFIRMATION",
    )

    # Act
    generator.process_message(session, "Тестов Иван, абв")

    # Assert
    assert session.state == DialogState.COLLECTING_DATA
    assert session.values == {}
    assert "**ФИО**" in session.message
    assert "Все поля готовы" not in session.message
    request_json.assert_called_once()


def test_normalized_integer_without_quote_is_rejected(
    generator, template_catalog_client, request_json, session, template
):
    # Arrange
    template_catalog_client.get_template_metadata.return_value = DocumentTemplate.model_validate(
        {
            "id": template.id,
            "title": template.title,
            "description": template.description,
            "fields": [{"key": "count", "type": "integer"}],
        }
    )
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
    assert "**Код**" in session.message
    assert "Пётр" not in request_json.call_args.args[1]


def test_invalid_date_blocks_rendering_until_corrected(generator, template_selector, request_json, renderer):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")
    generator.template_catalog_client.get_template_metadata.return_value = DocumentTemplate.model_validate(
        {
            "id": "form",
            "title": "Анкета",
            "description": "Бланк",
            "fields": [{"key": "date", "type": "date"}],
        }
    )
    renderer.render.return_value = b"docx"
    generator.template_catalog_client.get_template.return_value = (
        generator.template_catalog_client.get_template_metadata.return_value
    )
    generator.process_message(session, "Анкета")

    generator.process_message(session, "31.02.2027")
    assert session.state == DialogState.COLLECTING_DATA
    assert not session.values
    generator.process_message(session, "2027-03-01")
    assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
    renderer.render.assert_not_called()
    assert generator.render_completed_form(session) == ("Анкета", b"docx")
    assert session.values == {"date": "01.03.2027"}
    request_json.assert_not_called()


@pytest.mark.parametrize("answer", ["очная", "очно-заочная", "заочная"])
def test_study_choice_advances_to_course_without_interpretation(
    generator, template_selector, request_json, feedback, answer
):
    study_form = {
        "key": "study_form",
        "label": "Форма обучения",
        "type": "choice",
        "options": ["очная", "очно-заочная", "заочная"],
    }

    generator.template_catalog_client.get_template_metadata.return_value = DocumentTemplate.model_validate(
        {
            "id": "change_fio",
            "title": "Изменение ФИО",
            "description": "Заявление",
            "fields": [study_form, {"key": "course", "label": "Курс", "type": "integer"}],
        }
    )
    template_selector.select_template.return_value = TemplateSelection("change_fio")
    session = DialogSession()
    generator.process_message(session, "Изменение ФИО")
    assert session.options == ["очная", "очно-заочная", "заочная"]

    feedback.side_effect = None
    feedback.return_value = {"reply": "На каком курсе вы учитесь?"}
    generator.process_message(session, answer)

    assert session.values == {"study_form": answer}
    assert session.options == []
    assert session.message == "На каком курсе вы учитесь?"
    request_json.assert_not_called()


def test_matching_field_key_does_not_enable_autofill(generator, template_selector, request_json):
    generator.template_catalog_client.get_template_metadata.return_value = DocumentTemplate.model_validate(
        {
            "id": "form",
            "title": "Анкета",
            "description": "Бланк",
            "fields": [{"key": "email", "type": "string", "label": "Контактная почта"}],
        }
    )
    template_selector.select_template.return_value = TemplateSelection("form")
    session = DialogSession()

    generator.process_message(session, "Анкета", profile={"email": "student@example.org"})

    assert not session.values
    assert session.state == DialogState.COLLECTING_DATA
    request_json.assert_not_called()


def test_profile_error_is_explained_without_disclosing_values(generator, template_selector, request_json, feedback):
    session = DialogSession()
    template_selector.select_template.return_value = TemplateSelection("form")
    feedback.side_effect = None
    feedback.return_value = {"reply": "Какой у вас код?"}
    generator.process_message(session, "Анкета", profile={"full_name": "Пётр"})
    assert session.message.endswith("Какой у вас код?")
    request_json.assert_not_called()
    feedback.return_value = {"reply": "Имя берётся из профиля. Укажите код."}
    request_json.return_value = decision("update", updates={"person": "Иван"})

    generator.process_message(session, "Иван")

    assert session.message == feedback.return_value["reply"]
    assert session.values == {"person": "Пётр"}
    payload = feedback.call_args.args[1]
    assert json.loads(payload)["errors"]
    assert "Пётр" not in payload and "Иван" not in payload
    assert feedback.call_count == 2
