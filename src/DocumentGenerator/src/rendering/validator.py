import re
from datetime import date, datetime

import regex

from ..errors import FieldError
from ..templates.schemas import DocumentTemplate, FieldType, FieldValue, TemplateField


class FieldValidator:
    @classmethod
    def validate(cls, field: TemplateField, value: object) -> FieldValue:
        """Проверяет тип, формат и ограничения поля."""
        if field.type == FieldType.INTEGER:
            if type(value) is not int:
                raise FieldError("Введи целое число.")
            cls._bounds(field, value)
            return value
        if field.type == FieldType.BOOLEAN:
            if type(value) is not bool:
                raise FieldError("Ожидается логическое значение.")
            return value
        if not isinstance(value, str):
            raise FieldError("Введи текст.")
        text = value.strip()
        if not text or re.search(r"[\x00-\x08\x0b-\x1f]", text):
            raise FieldError("Введи непустое значение без управляющих символов.")
        if field.type == FieldType.DATE:
            text = cls._date(text)
        if field.type == FieldType.STRING:
            cls._bounds(field, len(text))
        if field.constraints.pattern:
            try:
                matched = regex.fullmatch(field.constraints.pattern, text, timeout=0.05)
            except (TimeoutError, regex.error):
                matched = None
            if not matched:
                raise FieldError(field.validation_hint or "Значение не соответствует формату поля.")
        if field.options and text not in field.options:
            raise FieldError("Выбери один из вариантов: " + ", ".join(field.options))
        return text

    @staticmethod
    def _bounds(field: TemplateField, number: int) -> None:
        """Проверяет диапазон числа или длины текста."""
        label = "значение" if field.type == FieldType.INTEGER else "число символов"
        bounds = field.constraints
        if bounds.min is not None and number < bounds.min:
            raise FieldError(f"Минимальное {label} — {bounds.min}.")
        if bounds.max is not None and number > bounds.max:
            raise FieldError(f"Максимальное {label} — {bounds.max}.")

    @staticmethod
    def _date(text: str) -> str:
        """Проверяет календарную дату и приводит её к формату DOCX."""
        for pattern in ("%d.%m.%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, pattern).strftime("%d.%m.%Y")
            except ValueError:
                continue
        raise FieldError("Укажи существующую дату в формате ДД.ММ.ГГГГ.")

    @classmethod
    def defaults(cls, template: DocumentTemplate) -> dict[str, FieldValue]:
        """Готовит значения, настроенные в шаблоне."""
        return {field.key: cls.validate_default(field) for field in template.fields if field.default is not None}

    @classmethod
    def validate_default(cls, field: TemplateField) -> FieldValue:
        """Разрешает служебный маркер текущей даты из сохранённых шаблонов."""
        value = field.default
        if field.type == FieldType.DATE and value in ("today", "сегодня"):
            value = date.today().isoformat()
        return cls.validate(field, value)

    @classmethod
    def context(cls, template: DocumentTemplate, values: dict[str, FieldValue]) -> dict[str, str]:
        """Проверяет данные перед подстановкой в DOCX."""
        if values.keys() - {field.key for field in template.fields}:
            raise FieldError("В данных есть неизвестные поля.")
        result = {}
        for field in template.fields:
            if field.key in values:
                result[field.key] = display_value(cls.validate(field, values[field.key]))
            elif field.required:
                raise FieldError(f"Заполни поле «{field.caption}».")
            else:
                result[field.key] = ""
        return result


def display_value(value: FieldValue) -> str:
    """Форматирует проверенное значение для бланка."""
    if isinstance(value, bool):
        return "да" if value else "нет"
    return str(value)
