import pytest
from document_generator.form_filling.form_replies import build_form_reply, build_summary_reply, get_state_reply
from document_generator.form_filling.models import DialogDecision
from document_generator.form_filling.models import DialogState
from form_decisions import decision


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


@pytest.mark.parametrize(("reply", "expected"), [
    ("{{fields}}\n\nФайл готов.", "Файл готов."),
    ("{{fields}} Файл готов.", "Файл готов."),
    ("`{{fields}}`\n\nФайл готов.", "Файл готов."),
    ("{{fields}}", ""),
])
def test_generated_reply_excludes_summary_marker(reply, expected):
    decision_data = decision("generate", reply=reply, reply_state="GENERATED")
    result = get_state_reply(DialogDecision.model_validate(decision_data), DialogState.GENERATED)
    assert result == expected
