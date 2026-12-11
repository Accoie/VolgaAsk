from template_management.errors import FieldError
from template_management.field_validation import FieldValidator
from template_management.template_models import TemplateField

from ..schemas import Confirmation, ExtractedFields

UNKNOWN_TEMPLATE_FIELDS = "В документе есть поля, отсутствующие в выбранном шаблоне."
REQUIRED_FIELD_MISSING = "Заполните обязательное поле."


def validate_fields(fields: list[TemplateField], document: Confirmation) -> ExtractedFields:
    """Проверяет внесённые значения и собирает ошибки по отдельным компонентам."""
    values = {}
    errors = {}
    for field in fields:
        value = document.values.get(field.key)
        if value is None:
            if field.required:
                errors[field.key] = REQUIRED_FIELD_MISSING
        else:
            try:
                value = FieldValidator.validate_value(field, value)
            except FieldError as error:
                errors[field.key] = str(error)
        values[field.key] = value
    if document.values.keys() - values.keys():
        raise ValueError(UNKNOWN_TEMPLATE_FIELDS)
    return ExtractedFields(template_id=document.template_id, revision=document.revision,
                           values=values, errors=errors, fields=fields)
