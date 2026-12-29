from template_contracts.template_models import DocumentTemplate, TemplateField

from .models import DialogSession


def list_missing_required_fields(session: DialogSession, template: DocumentTemplate) -> list[TemplateField]:
    """Находит обязательные поля, для которых ещё нет значения."""
    return [field for field in template.fields if field.required and field.key not in session.values]
