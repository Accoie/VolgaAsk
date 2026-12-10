import re

from ...errors import FieldError, ProviderError
from template_management.field_validation import FieldValidator
from template_management.template_models import DocumentTemplate, FieldType, FieldValue, TemplateField
from .. import messages
from ..models import DialogDecision, Replacement, DialogSession


LITERAL_FRAGMENT_PATTERN = r"(?<!\w){}(?!\w)"
MAX_CHANGE_HISTORY = 20


class UpdateHandler:
    @classmethod
    def apply_action(
        cls, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> list[str]:
        """Применяет проверенные правки и сохраняет прежние значения."""
        updates, errors = cls.validate_proposals(template, session.values, decision, [message])
        previous_values = {
            key: session.values.get(key)
            for key, value in updates.items()
            if value != session.values.get(key)
        }
        if previous_values:
            session.changes = [*session.changes[-(MAX_CHANGE_HISTORY - 1):], previous_values]
        session.values.update(updates)
        return errors

    @classmethod
    def validate_proposals(
        cls, template: DocumentTemplate, values: dict[str, FieldValue], decision: DialogDecision, sources: list[str]
    ) -> tuple[dict[str, FieldValue], list[str]]:
        """Проверяет происхождение предложенных значений и ограничения полей."""
        fields = {field.key: field for field in template.fields}
        proposals = dict(decision.updates)
        for edit in decision.replacements:
            proposals[edit.key] = cls._replace_fragment(values.get(edit.key), edit, sources)

        if proposals.keys() - fields.keys():
            raise ProviderError(messages.UNVERIFIED_UPDATE)
        for key, value in decision.updates.items():
            can_normalize = fields[key].type != FieldType.STRING
            if isinstance(value, str) and cls._quoted(value, sources):
                continue
            if not can_normalize or not cls._quoted(decision.evidence.get(key, ""), sources):
                raise ProviderError(messages.UNVERIFIED_UPDATE)
        return cls._validate_fields(fields, proposals)

    @classmethod
    def _replace_fragment(cls, previous: FieldValue | None, edit: Replacement, sources: list[str]) -> str:
        """Заменяет однозначно найденный фрагмент текущего значения."""
        if not isinstance(previous, str) or not edit.old or not cls._quoted(edit.new, sources):
            raise ProviderError(messages.UNVERIFIED_REPLACEMENT)
        matches = list(re.finditer(LITERAL_FRAGMENT_PATTERN.format(re.escape(edit.old)), previous))
        if len(matches) != 1:
            raise ProviderError(messages.AMBIGUOUS_REPLACEMENT)
        fragment_start, fragment_end = matches[0].span()
        return previous[:fragment_start] + edit.new + previous[fragment_end:]

    @staticmethod
    def _quoted(value: str, sources: list[str]) -> bool:
        """Проверяет, что значение встречается отдельным фрагментом реплики."""
        pattern = LITERAL_FRAGMENT_PATTERN.format(re.escape(value))
        return bool(value.strip()) and any(re.search(pattern, source) for source in sources)

    @staticmethod
    def _validate_fields(
        fields: dict[str, TemplateField], proposals: dict[str, FieldValue]
    ) -> tuple[dict[str, FieldValue], list[str]]:
        """Собирает проверенные значения и сообщения об ошибках полей."""
        updates: dict[str, FieldValue] = {}
        errors: list[str] = []
        for key, value in proposals.items():
            field = fields[key]
            try:
                updates[key] = FieldValidator.validate_value(field, value)
            except FieldError as error:
                errors.append(messages.FIELD_ERROR.format(caption=field.caption, error=error))
        return updates, errors
