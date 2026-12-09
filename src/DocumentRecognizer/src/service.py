import re
from bisect import bisect_right

from pydantic import ValidationError

from document_generator.errors import FieldError
from document_generator.field_validation import FieldValidator
from document_generator.document_templates.models import FieldType, TemplateField
from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechError

from .catalog import load_template, published_templates
from .ocr import recognize_lines
from .prompts import EXTRACT_FIELDS, SELECT_TEMPLATE
from .schemas import (
    MAX_TEXT_LENGTH, Confirmation, ExtractedFields, ExtractionRequest, ExtractionResponse, FieldEvidence,
    PublishedTemplate, RecognitionResult, TemplateSelection, Value,
)


class DocumentRecognizer:
    """Распознаёт фотографию и готовит поля для проверки сотрудником."""

    def __init__(self, model: BaseLLMProvider):
        self.model = model

    def recognize(self, photo: bytes) -> RecognitionResult:
        """Определяет шаблон и извлекает значения после одного прохода OCR."""
        blocks = recognize_lines(photo)
        text = "\n".join(block.text for block in blocks)
        if len(text) > MAX_TEXT_LENGTH:
            raise ValueError("Слишком много текста. Загрузите фотографию одной страницы.")
        result = RecognitionResult(templates=published_templates(), blocks=blocks, extracted=None)
        if not result.templates:
            result.notice = "Сначала опубликуйте шаблон в разделе управления документами."
            return result
        if not text:
            result.notice = "Текст не распознан. Выберите шаблон и заполните поля вручную."
            return result
        try:
            template = self.select_template(result.templates, text)
            if template:
                result.extracted = self.extract(ExtractionRequest(template_id=template.id, revision=template.revision, text=text))
            else:
                result.notice = "Выберите подходящий шаблон."
        except VolgatechError:
            result.notice = "Модель недоступна. Выберите шаблон для проверки полей."
        return result

    def select_template(self, templates: list[PublishedTemplate], text: str) -> PublishedTemplate | None:
        """Принимает только идентификатор из опубликованного каталога."""
        catalog = [item.model_dump(include={"id", "title"}) for item in templates]
        decision = self.model.request_json(SELECT_TEMPLATE, [catalog, text], TemplateSelection.model_json_schema())
        return next((item for item in templates if item.id == decision.get("template_id")), None)

    def extract(self, request: ExtractionRequest) -> ExtractedFields:
        """Возвращает редактируемые поля даже при неудаче модели."""
        title, fields = load_template(request.template_id, request.revision)
        values = {}
        source_lines = {}
        notice = ""
        if request.text.strip():
            description = [field.model_dump(exclude={"default"}) for field in fields]
            context = [{"template_title": title, "fields": description}, request.text]
            try:
                reply = self.model.request_json(EXTRACT_FIELDS, context, ExtractionResponse.model_json_schema())
                values, source_lines = supported_values(reply, fields, request.text)
            except VolgatechError:
                notice = "Не удалось извлечь значения моделью. Поля можно заполнить вручную."
        extracted = validate_fields(fields, Confirmation(template_id=request.template_id, revision=request.revision, values=values))
        extracted.notice = notice
        extracted.source_lines = source_lines
        return extracted


def validate_fields(fields: list[TemplateField], document: Confirmation) -> ExtractedFields:
    """Проверяет внесённые значения и собирает ошибки по отдельным компонентам."""
    values = {}
    errors = {}
    for field in fields:
        value = document.values.get(field.key)
        if value is None:
            if field.required:
                errors[field.key] = "Заполните обязательное поле."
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


def supported_values(reply: dict, fields: list[TemplateField], text: str) -> tuple[dict[str, Value], dict[str, list[int]]]:
    """Отбрасывает неизвестные поля, неподтверждённые цитаты и неоднозначные значения."""
    items = reply.get("items")
    if not isinstance(items, list):
        return {}, {}
    by_key = {field.key: field for field in fields}
    lines, starts, indices = [], [], []
    offset = 0
    for index, line in enumerate(text.split("\n")):
        normalized = " ".join(line.split())
        if normalized:
            lines.append(normalized)
            starts.append(offset)
            indices.append(index)
            offset += len(normalized) + 1
    source_text = " ".join(lines)
    values = {}
    source_lines = {}
    for item in items:
        try:
            proposal = FieldEvidence.model_validate(item)
        except ValidationError:
            continue
        field = by_key.get(proposal.key)
        if field is None or not is_supported(proposal, field, source_text):
            continue
        key = proposal.key
        if key in values and (type(values[key]) is not type(proposal.value) or values[key] != proposal.value):
            values[key] = None
            source_lines.pop(key, None)
        else:
            values[key] = proposal.value
            if span := evidence_span(proposal, source_text):
                start, end = span
                first = bisect_right(starts, start) - 1
                last = bisect_right(starts, end - 1)
                source_lines[key] = indices[first:last]
    return values, source_lines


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


def is_supported(proposal: FieldEvidence, field: TemplateField, text: str) -> bool:
    """Проверяет цитату OCR перед применением типизированного значения."""
    evidence = " ".join(proposal.evidence.split())
    if not evidence or evidence not in text:
        return False
    value = proposal.value
    if field.type == FieldType.CHOICE:
        return value in field.options
    if type(value) is int:
        return str(value) in re.findall(r"(?<!\w)-?\d+(?!\w)", evidence)
    if isinstance(value, str):
        quoted_value = " ".join(value.split())
        return bool(quoted_value) and quoted_value in evidence
    return True
