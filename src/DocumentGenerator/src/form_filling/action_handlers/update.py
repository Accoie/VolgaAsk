from template_contracts.literal_text import literal_spans, matches_single_choice

from template_contracts.template_models import DocumentTemplate, FieldType, FieldValue, TemplateField
from ...errors import FieldError, ProviderError
from template_contracts.field_validation import FieldValidator
from .. import messages
from ..fields import missing_required_fields
from ..models import DialogDecision, DialogSession, DialogState, Replacement


MAX_CHANGE_HISTORY = 20


class UpdateHandler:
    @classmethod
    def update_fields(
        cls, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> list[str]:
        """Применяет проверенные правки и сохраняет прежние значения."""
        requested = set(decision.updates) | {change.key for change in decision.replacements}
        if requested.intersection(session.profile_keys):
            return ["Данные из профиля нельзя изменить в чате."]
        validated_values, errors = cls.validate_requested_updates(template, session.values, decision, [message])
        if session.state == DialogState.COLLECTING_DATA and requested - session.values.keys():
            missing = missing_required_fields(session, template)
            if not missing or requested != {missing[0].key}:
                return ["Ответьте только на текущий вопрос.", *errors]
        values_before_update = {
            key: session.values.get(key)
            for key, value in validated_values.items()
            if value != session.values.get(key)
        }
        if values_before_update:
            retained_changes = session.changes[-(MAX_CHANGE_HISTORY - 1):]
            session.changes = [*retained_changes, values_before_update]
        session.values.update(validated_values)
        return errors

    @classmethod
    def validate_requested_updates(
        cls, template: DocumentTemplate, current_values: dict[str, FieldValue],
        decision: DialogDecision, source_messages: list[str],
    ) -> tuple[dict[str, FieldValue], list[str]]:
        """Проверяет происхождение предложенных значений и ограничения полей."""
        fields_by_key = {field.key: field for field in template.fields}
        requested_values = dict(decision.updates)
        for replacement in decision.replacements:
            current_value = current_values.get(replacement.key)
            requested_values[replacement.key] = cls._replace_field_fragment(
                current_value, replacement, source_messages
            )

        if requested_values.keys() - fields_by_key.keys():
            raise ProviderError(messages.UNVERIFIED_UPDATE)
        for key, value in decision.updates.items():
            field = fields_by_key[key]
            if field.type == FieldType.CHOICE:
                if not any(matches_single_choice(value, text, field.options) for text in source_messages):
                    raise ProviderError(messages.UNVERIFIED_UPDATE)
                continue
            value_appears_in_source = isinstance(value, str) and cls._appears_in_source(value, source_messages)
            if value_appears_in_source:
                continue
            allows_normalization = fields_by_key[key].type != FieldType.STRING
            evidence_text = decision.evidence.get(key, "")
            has_grounded_normalization = allows_normalization and cls._appears_in_source(evidence_text, source_messages)
            if not has_grounded_normalization:
                raise ProviderError(messages.UNVERIFIED_UPDATE)
        return cls._validate_field_values(fields_by_key, requested_values)

    @classmethod
    def _replace_field_fragment(
        cls, current_value: FieldValue | None, replacement: Replacement, source_messages: list[str]
    ) -> str:
        """Заменяет однозначно найденный фрагмент текущего значения."""
        if not isinstance(current_value, str) or not replacement.old:
            raise ProviderError(messages.UNVERIFIED_REPLACEMENT)
        if not cls._appears_in_source(replacement.new, source_messages):
            raise ProviderError(messages.UNVERIFIED_REPLACEMENT)

        matches = list(literal_spans(current_value, replacement.old))
        if len(matches) != 1:
            raise ProviderError("Не удалось однозначно определить заменяемую часть поля.")
        fragment_start, fragment_end = matches[0]
        return current_value[:fragment_start] + replacement.new + current_value[fragment_end:]

    @staticmethod
    def _appears_in_source(value: str, source_messages: list[str]) -> bool:
        """Проверяет, что значение встречается отдельным фрагментом реплики."""
        if not value.strip():
            return False
        return any(next(literal_spans(message, value), None) for message in source_messages)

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
