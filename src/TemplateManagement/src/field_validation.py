import re
from datetime import date, datetime

import regex

from .errors import FieldError
from .template_models import DocumentTemplate, FieldType, FieldValue, TemplateField

UNKNOWN_FIELDS = "В данных есть неизвестные поля."
REQUIRED_FIELD_MISSING = "Заполните поле «{caption}»."
INTEGER_REQUIRED = "Введите целое число."
TEXT_REQUIRED = "Введите текст."
INVALID_TEXT = "Введите непустое значение без управляющих символов."
FIELD_PATTERN_MISMATCH = "Значение не соответствует формату поля."
INVALID_CHOICE = "Выберите один из вариантов: {options}"
MINIMUM_FIELD_BOUND = "Минимальное {label} — {value}."
MAXIMUM_FIELD_BOUND = "Максимальное {label} — {value}."
INVALID_CALENDAR_DATE = "Укажите существующую дату в формате ДД.ММ.ГГГГ."

CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f]")
FIELD_PATTERN_TIMEOUT_SECONDS = 0.05


class FieldValidator:
    @classmethod
    def prepare_docx_substitutions(
        cls, template: DocumentTemplate, field_values: dict[str, FieldValue]
    ) -> dict[str, str]:
        """Проверяет заполненные поля и готовит строки для подстановки в DOCX."""
        template_keys = {field.key for field in template.fields}
        if field_values.keys() - template_keys:
            raise FieldError(UNKNOWN_FIELDS)
        substitutions = {}
        for field in template.fields:
            if field.key in field_values:
                validated_value = cls.validate_value(field, field_values[field.key])
                substitutions[field.key] = str(validated_value)
                continue
            if field.required:
                raise FieldError(REQUIRED_FIELD_MISSING.format(caption=field.caption))
            substitutions[field.key] = ""
        return substitutions

    @classmethod
    def resolve_template_defaults(cls, template: DocumentTemplate) -> dict[str, FieldValue]:
        """Готовит значения по умолчанию для всех полей шаблона."""
        return {field.key: cls.resolve_field_default(field) for field in template.fields if field.default is not None}

    @classmethod
    def resolve_field_default(cls, field: TemplateField) -> FieldValue:
        """Разрешает маркер текущей даты и проверяет значение по умолчанию."""
        default_value = field.default
        if field.type == FieldType.DATE and default_value in ("today", "сегодня"):
            default_value = date.today().isoformat()
        return cls.validate_value(field, default_value)

    @classmethod
    def validate_value(cls, field: TemplateField, value: object) -> FieldValue:
        """Проверяет тип, формат и ограничения поля."""
        match field.type:
            case FieldType.INTEGER:
                if type(value) is not int:
                    raise FieldError(INTEGER_REQUIRED)
                cls._check_bounds(field, value)
                return value
            case _:
                return cls._validate_text_value(field, value)

    @classmethod
    def _validate_text_value(cls, field: TemplateField, value: object) -> str:
        """Проверяет текстовые значения и форматирует даты."""
        if not isinstance(value, str):
            raise FieldError(TEXT_REQUIRED)
        normalized_text = value.strip()
        if not normalized_text or CONTROL_CHARACTERS.search(normalized_text):
            raise FieldError(INVALID_TEXT)
        match field.type:
            case FieldType.DATE:
                normalized_text = cls._normalize_date(normalized_text)
            case FieldType.STRING | FieldType.CHOICE:
                cls._check_bounds(field, len(normalized_text))
        if pattern := field.constraints.pattern:
            try:
                format_match = regex.fullmatch(pattern, normalized_text, timeout=FIELD_PATTERN_TIMEOUT_SECONDS)
            except (TimeoutError, regex.error):
                format_match = None
            if not format_match:
                raise FieldError(field.validation_hint or FIELD_PATTERN_MISMATCH)
        if field.type == FieldType.CHOICE and value not in field.options:
            raise FieldError(INVALID_CHOICE.format(options=", ".join(field.options)))
        return normalized_text

    @staticmethod
    def _check_bounds(field: TemplateField, measured_value: int) -> None:
        """Проверяет диапазон числа или длины текста."""
        bound_label = "значение" if field.type == FieldType.INTEGER else "число символов"
        bounds = field.constraints
        if bounds.min is not None and measured_value < bounds.min:
            raise FieldError(MINIMUM_FIELD_BOUND.format(label=bound_label, value=bounds.min))
        if bounds.max is not None and measured_value > bounds.max:
            raise FieldError(MAXIMUM_FIELD_BOUND.format(label=bound_label, value=bounds.max))

    @staticmethod
    def _normalize_date(date_text: str) -> str:
        """Проверяет календарную дату и приводит её к формату DOCX."""
        for input_format in ("%d.%m.%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(date_text, input_format).strftime("%d.%m.%Y")
            except ValueError:
                continue
        raise FieldError(INVALID_CALENDAR_DATE)
