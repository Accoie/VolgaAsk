from datetime import date

from pydantic import BaseModel

from template_management.template_models import DocumentTemplate, FieldValue, TemplateChoice, TemplateField
from .models import DialogSession, DialogState


class FormFillingContext(BaseModel):
    document: str
    state: DialogState
    today: date
    fields: list[TemplateField]
    values: dict[str, FieldValue]
    missing: list[str]
    current_question: str
    recent_messages: list[str]
    initial_messages: list[str]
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
        values=session.values,
        missing=[field.key for field in template.fields if field.required and field.key not in session.values],
        current_question=session.message,
        recent_messages=session.recent_messages,
        initial_messages=session.initial_messages,
        changes=session.changes[-1:],
        message=message,
    )
