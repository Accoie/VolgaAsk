from bisect import bisect_right
from collections.abc import Iterator

from pydantic import ValidationError
from template_contracts.literal_text import literal_spans, matches_evidence
from template_contracts.template_models import FieldType, TemplateField

from ..schemas import FieldEvidence, Value


def extract_verified_values(
    reply: dict, fields: list[TemplateField], text: str,
) -> tuple[dict[str, Value], dict[str, list[int]]]:
    """Отбрасывает неизвестные поля, неподтверждённые цитаты и неоднозначные значения."""
    items = reply.get("items")
    if not isinstance(items, list):
        return {}, {}
    source_text, line_starts, line_numbers = index_recognized_lines(text)
    values: dict[str, Value] = {}
    source_lines: dict[str, list[int]] = {}
    for proposal in iter_verified_proposals(items, fields, source_text):
        key = proposal.key
        has_conflicting_value = key in values and (
            type(values[key]) is not type(proposal.value) or values[key] != proposal.value
        )
        if has_conflicting_value:
            values[key] = None
            source_lines.pop(key, None)
            continue
        values[key] = proposal.value
        if span := find_evidence_span(proposal, source_text):
            start, end = span
            first = bisect_right(line_starts, start) - 1
            last = bisect_right(line_starts, end - 1)
            source_lines[key] = line_numbers[first:last]
    return values, source_lines


def iter_verified_proposals(
    items: list[object], fields: list[TemplateField], source_text: str,
) -> Iterator[FieldEvidence]:
    fields_by_key = {field.key: field for field in fields}
    for item in items:
        try:
            proposal = FieldEvidence.model_validate(item)
        except ValidationError:
            continue
        field = fields_by_key.get(proposal.key)
        if field is None:
            continue
        candidate = resolve_evidence(proposal, field, source_text)
        if candidate is not None and value_matches_evidence(candidate, field, source_text):
            yield candidate


def resolve_evidence(
    proposal: FieldEvidence, field: TemplateField, source_text: str,
) -> FieldEvidence | None:
    """Восстанавливает цитату только для единственного дословного совпадения."""
    if "evidence" in proposal.model_fields_set:
        return proposal
    if field.type == FieldType.CHOICE:
        return None
    quote = " ".join(str(proposal.value).split())
    if not quote or source_text.count(quote) != 1:
        return None
    return proposal.model_copy(update={"evidence": quote})


def index_recognized_lines(text: str) -> tuple[str, list[int], list[int]]:
    """Сопоставляет позиции в нормализованном тексте с номерами исходных строк OCR."""
    lines, starts, indices = [], [], []
    offset = 0
    for index, line in enumerate(text.split("\n")):
        normalized = " ".join(line.split())
        if normalized:
            lines.append(normalized)
            starts.append(offset)
            indices.append(index)
            offset += len(normalized) + 1
    return " ".join(lines), starts, indices


def find_evidence_span(proposal: FieldEvidence, source_text: str) -> tuple[int, int] | None:
    """Привязывает значение к строкам его подтверждённой цитаты до форматирования поля."""
    quote = " ".join(proposal.evidence.split())
    start = source_text.find(quote)
    if start < 0 or source_text.find(quote, start + 1) >= 0:
        return None
    value = " ".join(str(proposal.value).split())
    position = quote.find(value)
    if position >= 0 and quote.find(value, position + 1) < 0:
        return start + position, start + position + len(value)
    return start, start + len(quote)


def value_matches_evidence(proposal: FieldEvidence, field: TemplateField, text: str) -> bool:
    """Проверяет цитату OCR перед применением типизированного значения."""
    evidence = " ".join(proposal.evidence.split())
    value = proposal.value
    if isinstance(value, str):
        value = " ".join(value.split())
    if not matches_evidence(field, value, evidence, text):
        return False
    if field.type == FieldType.CHOICE:
        return has_complete_choice_quote(text, evidence, field.options)
    return True


def has_complete_choice_quote(text: str, quote: str, options: list[str]) -> bool:
    """Не принимает вырезанную часть более длинного варианта из исходной строки."""
    folded_text = text.casefold()
    spans = list(literal_spans(folded_text, quote.casefold()))
    if len(spans) != 1:
        return False
    start, end = spans[0]
    for option in options:
        normalized = " ".join(option.split()).casefold()
        for left, right in literal_spans(folded_text, normalized):
            overlaps = left < end and start < right
            if overlaps and (left < start or right > end):
                return False
    return True
