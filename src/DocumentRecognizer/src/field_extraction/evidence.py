import re
from bisect import bisect_right

from pydantic import ValidationError

from template_management.template_models import FieldType, TemplateField

from ..schemas import FieldEvidence, Value

INTEGER_IN_EVIDENCE = re.compile(r"(?<!\w)-?\d+(?!\w)")


def extract_verified_values(reply: dict, fields: list[TemplateField], text: str) -> tuple[dict[str, Value], dict[str, list[int]]]:
    """Отбрасывает неизвестные поля, неподтверждённые цитаты и неоднозначные значения."""
    items = reply.get("items")
    if not isinstance(items, list):
        return {}, {}
    by_key = {field.key: field for field in fields}
    source_text, line_starts, line_numbers = index_ocr_lines(text)
    values = {}
    source_lines = {}
    for item in items:
        try:
            proposal = FieldEvidence.model_validate(item)
        except ValidationError:
            continue
        field = by_key.get(proposal.key)
        if field is None or not value_matches_evidence(proposal, field, source_text):
            continue
        key = proposal.key
        has_conflicting_value = key in values and (
            type(values[key]) is not type(proposal.value) or values[key] != proposal.value
        )
        if has_conflicting_value:
            values[key] = None
            source_lines.pop(key, None)
            continue
        values[key] = proposal.value
        if span := evidence_span(proposal, source_text):
            start, end = span
            first = bisect_right(line_starts, start) - 1
            last = bisect_right(line_starts, end - 1)
            source_lines[key] = line_numbers[first:last]
    return values, source_lines


def index_ocr_lines(text: str) -> tuple[str, list[int], list[int]]:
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


def evidence_span(proposal: FieldEvidence, source_text: str) -> tuple[int, int] | None:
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
    if not evidence or evidence not in text:
        return False
    value = proposal.value
    if field.type == FieldType.CHOICE:
        return value in field.options
    if type(value) is int:
        return str(value) in INTEGER_IN_EVIDENCE.findall(evidence)
    if isinstance(value, str):
        quoted_value = " ".join(value.split())
        return bool(quoted_value) and quoted_value in evidence
    return True
