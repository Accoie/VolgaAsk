from number_parser import parse

from template_contracts.field_validation import FieldValidator
from template_contracts.literal_text import contains_value, literal_spans, matches_evidence, single_integer
from template_contracts.template_models import DocumentTemplate, FieldType, FieldValue, TemplateField

from ...errors import FieldError, ProviderError
from .. import messages
from ..fields import list_missing_required_fields
from ..models import DialogDecision, DialogSession, DialogState, Replacement


MAX_CHANGE_HISTORY = 20


class FieldUpdateHandler:
    @classmethod
    def update_fields(
        cls, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> list[str]:
        """Применяет проверенные правки и сохраняет прежние значения."""
        requested = set(decision.updates) | {change.key for change in decision.replacements}
        if requested.intersection(session.profile_keys):
            return ["Поле профиля доступно только для чтения."]
        validated_values, errors = cls.validate_requested_updates(template, session.values, decision, [message])
        if session.state == DialogState.COLLECTING_DATA and requested - session.values.keys():
            missing = list_missing_required_fields(session, template)
            if not missing or requested != {missing[0].key}:
                return ["Допустимо заполнить только текущее поле.", *errors]
        if errors:
            return errors
        values_before_update = {
            key: session.values.get(key)
            for key, value in validated_values.items()
            if value != session.values.get(key)
        }
        if values_before_update:
            retained_changes = session.changes[-(MAX_CHANGE_HISTORY - 1):]
            session.changes = [*retained_changes, values_before_update]
        session.values.update(validated_values)
        return []

    @classmethod
    def validate_requested_updates(
        cls, template: DocumentTemplate, current_values: dict[str, FieldValue],
        decision: DialogDecision, source_messages: list[str],
    ) -> tuple[dict[str, FieldValue], list[str]]:
        """Проверяет происхождение предложенных значений и ограничения полей."""
        fields_by_key = {field.key: field for field in template.fields}
        requested_values = dict(decision.updates)
        for replacement in decision.replacements:
            field = fields_by_key.get(replacement.key)
            if field is None or field.type != FieldType.STRING:
                raise ProviderError(messages.UNVERIFIED_REPLACEMENT)
            current_value = current_values.get(replacement.key)
            requested_values[replacement.key] = cls._replace_field_fragment(
                current_value, replacement, source_messages
            )

        if requested_values.keys() - fields_by_key.keys():
            raise ProviderError(messages.UNVERIFIED_UPDATE)
        for key, value in decision.updates.items():
            field = fields_by_key[key]
            evidence = decision.evidence.get(key, "")
            if not any(cls._matches_field_evidence(field, value, evidence, text) for text in source_messages):
                raise ProviderError(messages.UNVERIFIED_UPDATE)
        return cls._validate_field_values(fields_by_key, requested_values)

    @classmethod
    def _replace_field_fragment(
        cls, current_value: FieldValue | None, replacement: Replacement, source_messages: list[str]
    ) -> str:
        """Заменяет однозначно найденный фрагмент текущего значения."""
        if not isinstance(current_value, str) or not replacement.old:
            raise ProviderError(messages.UNVERIFIED_REPLACEMENT)
        if not replacement.new.strip() or not any(contains_value(text, replacement.new) for text in source_messages):
            raise ProviderError(messages.UNVERIFIED_REPLACEMENT)

        matches = list(literal_spans(current_value, replacement.old))
        if len(matches) != 1:
            raise ProviderError("Не удалось однозначно определить заменяемую часть поля.")
        fragment_start, fragment_end = matches[0]
        return current_value[:fragment_start] + replacement.new + current_value[fragment_end:]

    @staticmethod
    def _matches_field_evidence(field: TemplateField, value: FieldValue, evidence: str, text: str) -> bool:
        if field.type == FieldType.CHOICE:
            return matches_evidence(field, value, text, text)
        if field.type == FieldType.INTEGER:
            return verify_integer(value, evidence, text)
        if not isinstance(value, str):
            return False
        quote = evidence if field.type == FieldType.DATE and evidence else value
        return matches_evidence(field, value, quote, text)

    @staticmethod
    def _validate_field_values(
        fields_by_key: dict[str, TemplateField], requested_values: dict[str, FieldValue]
    ) -> tuple[dict[str, FieldValue], list[str]]:
        """Собирает проверенные значения и сообщения об ошибках полей."""
        validated_values: dict[str, FieldValue] = {}
        errors: list[str] = []
        for key, value in requested_values.items():
            field = fields_by_key[key]
            try:
                validated_values[key] = FieldValidator.validate_value(field, value)
            except FieldError as error:
                errors.append(messages.FIELD_ERROR.format(caption=field.caption, error=error))
        return validated_values, errors


def verify_integer(value: FieldValue, evidence: str, text: str) -> bool:
    """Цитата и полный ответ должны подтверждать одно и то же число."""
    if type(value) is not int or not contains_value(text, evidence):
        return False
    if any(char.isdecimal() for char in text):
        return single_integer(text) == value and single_integer(evidence) == value
    normalized = parse(text, language="ru")
    quote = parse(evidence, language="ru")
    return single_integer(normalized) == value and single_integer(quote) == value
