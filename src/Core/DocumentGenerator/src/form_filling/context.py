from datetime import date

from pydantic import BaseModel
from template_contracts.template_models import DocumentTemplate, FieldValue, TemplateChoice, TemplateField

from .fields import list_missing_required_fields
from .models import DialogSession, DialogState


class FormFillingContext(BaseModel):
    document: str
    state: DialogState
    today: date
    fields: list[TemplateField]
    values: dict[str, FieldValue]
    read_only: list[str]
    missing: list[str]
    current_question: str
    recent_messages: list[str]
    changes: list[dict[str, FieldValue | None]]
    message: str


class TemplateSelectionContext(BaseModel):
    """Кандидаты и исходная реплика для выбора шаблона."""

    catalog: list[TemplateChoice]
    message: str


def build_form_context(template: DocumentTemplate, session: DialogSession, message: str) -> FormFillingContext:
    """Собирает данные формы и текущего шага для интерпретации сообщения."""
    return FormFillingContext(
        document=template.title,
        state=session.state,
        today=date.today(),
        fields=template.fields,
        values={key: value for key, value in session.values.items() if key not in session.profile_keys},
        read_only=session.profile_keys,
        missing=[field.key for field in list_missing_required_fields(session, template)],
        current_question=session.message
        if session.state == DialogState.COLLECTING_DATA or not session.profile_keys
        else "",
        recent_messages=session.recent_messages,
        changes=session.changes[-1:],
        message=message,
    )
