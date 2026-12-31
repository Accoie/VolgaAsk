import logging
from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter

from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechError
from template_contracts.catalog import TemplateCatalogClient
from template_contracts.errors import DocumentError

from .catalog import RecognitionTemplate, list_published_templates, load_template
from .document_text import read_document
from .field_extraction.evidence import extract_verified_values
from .field_extraction.validation import validate_fields
from .instructions.field_extraction import FIELD_EXTRACTION_INSTRUCTION
from .instructions.template_selection import TEMPLATE_SELECTION_INSTRUCTION
from .ocr.line_recognition import recognize_lines
from .schemas import (
    MAX_TEXT_LENGTH,
    ExtractedFields,
    ExtractionRequest,
    ExtractionResponse,
    FieldValidationRequest,
    PublishedTemplate,
    RecognitionResult,
    TextBlock,
)

PUBLISHED_TEMPLATE_REQUIRED = "Сначала опубликуйте шаблон в разделе управления документами."
NO_OCR_TEXT = "Текст не распознан. Выберите шаблон и заполните поля вручную."
TEMPLATE_SELECTION_REQUIRED = "Выберите подходящий шаблон."
MODEL_UNAVAILABLE = "Модель недоступна. Выберите шаблон для проверки полей."
FIELD_EXTRACTION_FAILED = "Не удалось извлечь значения моделью. Поля можно заполнить вручную."

logger = logging.getLogger("uvicorn.error.recognition")


@contextmanager
def measure_stage(stage: str) -> Iterator[None]:
    """Записывает длительность этапа без текста, имён файлов и данных заявителя."""
    started = perf_counter()
    try:
        yield
    finally:
        logger.info("recognition stage=%s seconds=%.3f", stage, perf_counter() - started)


def read_blocks(content: bytes, media_type: str) -> list[TextBlock]:
    if media_type in ("image/jpeg", "image/png"):
        with measure_stage("photo_ocr"):
            return recognize_lines(content)
    with measure_stage("read_document"):
        return read_document(content, media_type)


class DocumentRecognizer:
    """Распознаёт заявление и готовит поля для проверки сотрудником."""

    def __init__(self, model: BaseLLMProvider):
        self.model = model
        self.template_search = TemplateCatalogClient()

    def recognize(self, content: bytes, media_type: str = "image/jpeg") -> RecognitionResult:
        """Определяет шаблон и извлекает значения из текста заявления."""
        blocks = read_blocks(content, media_type)
        text = "\n".join(block.text for block in blocks)
        if len(text) > MAX_TEXT_LENGTH:
            raise ValueError(f"В заявлении должно быть не более {MAX_TEXT_LENGTH} символов.")
        result = RecognitionResult(templates=[], blocks=blocks, extracted=None)
        try:
            with measure_stage("list_templates"):
                result.templates = list_published_templates()
            self._extract_from_published_templates(text, result)
        except VolgatechError:
            result.notice = MODEL_UNAVAILABLE
        except DocumentError as error:
            result.notice = str(error)
        return result

    def _extract_from_published_templates(self, text: str, result: RecognitionResult) -> None:
        if not result.templates:
            result.notice = PUBLISHED_TEMPLATE_REQUIRED
            return
        if not text:
            result.notice = NO_OCR_TEXT
            return
        template = self.select_template(text)
        if template is None:
            result.notice = TEMPLATE_SELECTION_REQUIRED
            return
        request = ExtractionRequest(template_id=template.id, revision=template.revision, text=text)
        result.extracted = self.extract(request)

    def select_template(self, text: str) -> PublishedTemplate | None:
        """Принимает только идентификатор из кандидатов по тексту OCR."""
        with measure_stage("search_templates"):
            candidates = self.template_search.search(text)
        if not candidates:
            return None

        candidates_by_id = {
            candidate.id: PublishedTemplate(id=candidate.id, revision=candidate.revision, title=candidate.title)
            for candidate in candidates
        }
        with measure_stage("select_template"):
            return self._choose_candidate(candidates_by_id, text)

    def _choose_candidate(
        self, candidates_by_id: dict[str, PublishedTemplate], text: str,
    ) -> PublishedTemplate | None:
        candidate_titles = [
            template.model_dump(include={"id", "title"}) for template in candidates_by_id.values()
        ]
        schema = {
            "type": "object",
            "properties": {"template_id": {"enum": [*candidates_by_id, None]}},
            "required": ["template_id"],
            "additionalProperties": False,
        }
        decision = self.model.request_json(TEMPLATE_SELECTION_INSTRUCTION, [candidate_titles, text], schema)
        template_id = decision.get("template_id")
        if not isinstance(template_id, str):
            return None
        return candidates_by_id.get(template_id)

    def extract(self, request: ExtractionRequest) -> ExtractedFields:
        """Возвращает редактируемые поля даже при неудаче модели."""
        has_text = bool(request.text.strip())
        with measure_stage("load_template"):
            template = load_template(request.template_id, request.revision, include_layout=has_text)
        fields = template.fields
        confirmation = FieldValidationRequest(template_id=request.template_id, revision=request.revision, values={})
        if not has_text:
            return validate_fields(fields, confirmation)

        try:
            with measure_stage("extract_fields"):
                reply = self._request_field_evidence(template, request.text)
        except VolgatechError:
            extracted = validate_fields(fields, confirmation)
            extracted.notice = FIELD_EXTRACTION_FAILED
            return extracted

        confirmation.values, source_lines = extract_verified_values(reply, fields, request.text)
        extracted = validate_fields(fields, confirmation)
        extracted.source_lines = source_lines
        return extracted

    def _request_field_evidence(self, template: RecognitionTemplate, text: str) -> dict:
        """Запрашивает значения полей вместе с подтверждающими цитатами OCR."""
        descriptions = [
            field.model_dump(exclude={"default", "profile_key"}, exclude_defaults=True, exclude_none=True)
            for field in template.fields
        ]
        context = [{"template_title": template.title, "fields": descriptions, "layout": template.layout}, text]
        return self.model.request_json(FIELD_EXTRACTION_INSTRUCTION, context, ExtractionResponse.model_json_schema())
