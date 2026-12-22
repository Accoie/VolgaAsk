from template_contracts.errors import FieldError
from template_contracts.field_validation import FieldValidator
from template_contracts.template_models import TemplateField

from ..schemas import FieldValidationRequest, ExtractedFields

REQUIRED_FIELD_MISSING = "Заполните обязательное поле."


def validate_fields(fields: list[TemplateField], document: FieldValidationRequest) -> ExtractedFields:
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
        raise ValueError("В документе есть поля, отсутствующие в выбранном шаблоне.")
    return ExtractedFields(template_id=document.template_id, revision=document.revision,
                           values=values, errors=errors, fields=fields)
