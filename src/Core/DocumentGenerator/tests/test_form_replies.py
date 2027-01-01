import json

import pytest
from document_generator.form_filling.form_replies import FormReplyWriter, build_summary_reply, get_state_reply
from document_generator.form_filling.models import DialogDecision, DialogState
from form_decisions import decision
from template_contracts.template_models import TemplateField


def test_description_guides_the_model_without_becoming_the_reply(template, model, feedback):
    field = template.fields[0].model_copy(update={"description": "Полное имя заявителя"})
    feedback.side_effect = None
    feedback.return_value = {"reply": "Как вас зовут?"}

    reply = FormReplyWriter(model).request_feedback(field, [])

    context = json.loads(feedback.call_args.args[1])
    assert context["field"]["description"] == field.description
    assert reply == "Как вас зовут?"


def test_build_form_reply_returns_question_without_changing_session(template, session, model):
    # Arrange
    session.message = "Предыдущий ответ."
    form_decision = DialogDecision.model_validate(decision("reply", reply="Как тебя зовут?"))

    # Act
    reply = FormReplyWriter(model).compose(session, template, form_decision, [], template.fields[0])

    # Assert
    assert reply == "Как тебя зовут?"
    assert session.message == "Предыдущий ответ."
    model.request_json.assert_not_called()


def test_summary_preserves_quotes_and_escapes_markdown_in_saved_values(template, session):
    # Arrange
    session.values = {"person": "O'Connor 'отдел' «Кадры» [1] <код> _текст_"}

    # Act
    reply = build_summary_reply("", template, session)

    # Assert
    assert r"**ФИО**: O'Connor 'отдел' «Кадры» \[1\] \<код\> \_текст\_" in reply


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("{{fields}}\n\nФайл готов.", "Файл готов."),
        ("{{fields}} Файл готов.", "Файл готов."),
        ("`{{fields}}`\n\nФайл готов.", "Файл готов."),
        ("{{fields}}", ""),
    ],
)
def test_generated_reply_excludes_summary_marker(reply, expected):
    decision_data = decision("generate", reply=reply, reply_state="GENERATED")
    result = get_state_reply(DialogDecision.model_validate(decision_data), DialogState.GENERATED)
    assert result == expected


@pytest.mark.parametrize("reply", ["", "   ", "{{fields}}", "`ФИО`", "**ФИО**"])
def test_invalid_feedback_explains_what_to_enter(template, session, model, feedback, reply):
    field = template.fields[0].model_copy(update={"description": None})
    feedback.side_effect = None
    feedback.return_value = {"reply": reply}

    result = FormReplyWriter(model).compose(session, template, None, [], field)

    assert result == "Заполните поле «ФИО» в следующем сообщении."


@pytest.mark.parametrize(
    ("field_type", "expected"),
    [("date", "ДД.ММ.ГГГГ"), ("choice", "кнопок"), ("integer", "целое число")],
)
def test_unavailable_model_keeps_field_instructions(model, field_type, expected):
    field = TemplateField.model_validate({
        "key": "value", "label": "Параметр", "type": field_type,
        "options": ["А", "Б"] if field_type == "choice" else [],
        "description": "Сведения из справки",
    })

    reply = FormReplyWriter(model).request_feedback(field, [])

    assert expected in reply
    assert "Сведения из справки" in reply


def test_field_feedback_receives_template_context_without_answers(template, session, model, feedback):
    session.values = {"person": "Тестов Иван"}
    field = template.fields[1].model_copy(update={"validation_hint": "Три цифры"})

    reply = FormReplyWriter(model).compose(session, template, None, [], field)

    payload = feedback.call_args.args[1]
    context = json.loads(payload)
    assert context["document"] == template.title
    assert context["field"]["validation_hint"] == "Три цифры"
    assert "Тестов Иван" not in payload
    assert "Три цифры" in reply
