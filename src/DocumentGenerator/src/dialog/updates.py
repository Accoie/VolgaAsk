import re

from ..errors import FieldError, ProviderError
from ..rendering.validator import FieldValidator
from ..templates.schemas import DocumentTemplate, FieldType, FieldValue, TemplateField
from . import messages
from .schemas import DialogDecision, Replacement


def validated_updates(
    template: DocumentTemplate, values: dict[str, FieldValue], decision: DialogDecision, sources: list[str]
) -> tuple[dict[str, FieldValue], list[str]]:
    """Проверяет предложенные правки перед изменением сессии."""
    fields = {field.key: field for field in template.fields}
    proposals = dict(decision.updates)
    for edit in decision.replacements:
        proposals[edit.key] = replace_fragment(values.get(edit.key), edit, sources)

    unknown_fields = proposals.keys() - fields.keys()
    if unknown_fields:
        raise ProviderError(messages.UNVERIFIED_UPDATE)
    for key, value in decision.updates.items():
        field = fields[key]
        can_normalize = field.type != FieldType.STRING or bool(field.options)
        if isinstance(value, str) and quoted(value, sources):
            continue
        if not can_normalize or not quoted(decision.evidence.get(key, ""), sources):
            raise ProviderError(messages.UNVERIFIED_UPDATE)
    return validate_fields(fields, proposals)


def replace_fragment(previous: FieldValue | None, edit: Replacement, sources: list[str]) -> str:
    """Заменяет однозначно найденный фрагмент текущего значения."""
    if not isinstance(previous, str) or not edit.old or not quoted(edit.new, sources):
        raise ProviderError(messages.UNVERIFIED_REPLACEMENT)
    matches = list(re.finditer(fragment_pattern(edit.old), previous))
    if len(matches) != 1:
        raise ProviderError(messages.AMBIGUOUS_REPLACEMENT)
    fragment_start, fragment_end = matches[0].span()
    return previous[:fragment_start] + edit.new + previous[fragment_end:]


def quoted(value: str, sources: list[str]) -> bool:
    """Проверяет, что значение встречается отдельным фрагментом реплики."""
    pattern = fragment_pattern(value)
    return bool(value.strip()) and any(re.search(pattern, source) for source in sources)


def fragment_pattern(value: str) -> str:
    """Ищет буквальный фрагмент с границами слов."""
    return r"(?<!\w)" + re.escape(value) + r"(?!\w)"


def validate_fields(
    fields: dict[str, TemplateField], proposals: dict[str, FieldValue]
) -> tuple[dict[str, FieldValue], list[str]]:
    """Проверяет значения по ограничениям полей шаблона."""
    updates: dict[str, FieldValue] = {}
    errors: list[str] = []
    for key, value in proposals.items():
        field = fields[key]
        try:
            updates[key] = FieldValidator.validate(field, value)
        except FieldError as error:
            errors.append(messages.FIELD_ERROR.format(caption=field.caption, error=error))
    return updates, errors
