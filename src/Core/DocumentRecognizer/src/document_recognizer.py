from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechError
from template_contracts.catalog import TemplateCatalogClient
from template_contracts.errors import DocumentError
from template_contracts.template_models import TemplateField

from .catalog import list_published_templates, load_template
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
)

PUBLISHED_TEMPLATE_REQUIRED = "Сначала опубликуйте шаблон в разделе управления документами."
NO_OCR_TEXT = "Текст не распознан. Выберите шаблон и заполните поля вручную."
TEMPLATE_SELECTION_REQUIRED = "Выберите подходящий шаблон."
MODEL_UNAVAILABLE = "Модель недоступна. Выберите шаблон для проверки полей."
FIELD_EXTRACTION_FAILED = "Не удалось извлечь значения моделью. Поля можно заполнить вручную."


class DocumentRecognizer:
    """Распознаёт заявление и готовит поля для проверки сотрудником."""

    def __init__(self, model: BaseLLMProvider):
        self.model = model
        self.template_search = TemplateCatalogClient()

    def recognize(self, content: bytes, media_type: str = "image/jpeg") -> RecognitionResult:
        """Определяет шаблон и извлекает значения из текста заявления."""
        if media_type in ("image/jpeg", "image/png"):
            blocks = recognize_lines(content)
        else:
            blocks = read_document(content, media_type)
        text = "\n".join(block.text for block in blocks)
        if len(text) > MAX_TEXT_LENGTH:
            raise ValueError(f"В заявлении должно быть не более {MAX_TEXT_LENGTH} символов.")
        result = RecognitionResult(templates=[], blocks=blocks, extracted=None)
        try:
            result.templates = list_published_templates()
        except DocumentError as error:
            result.notice = str(error)
            return result
        if not result.templates:
            result.notice = PUBLISHED_TEMPLATE_REQUIRED
            return result
        if not text:
            result.notice = NO_OCR_TEXT
            return result
        try:
            template = self.select_template(text)
            if template is None:
                result.notice = TEMPLATE_SELECTION_REQUIRED
                return result
            request = ExtractionRequest(template_id=template.id, revision=template.revision, text=text)
            result.extracted = self.extract(request)
        except VolgatechError:
            result.notice = MODEL_UNAVAILABLE
        except DocumentError as error:
            result.notice = str(error)
        return result

    def select_template(self, text: str) -> PublishedTemplate | None:
        """Принимает только идентификатор из кандидатов по тексту OCR."""
        candidates = self.template_search.search(text)
        if not candidates:
            return None

        candidates_by_id = {
            candidate.id: PublishedTemplate(id=candidate.id, revision=candidate.revision, title=candidate.title)
            for candidate in candidates
        }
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
        title, fields = load_template(request.template_id, request.revision)
        confirmation = FieldValidationRequest(template_id=request.template_id, revision=request.revision, values={})
        if not request.text.strip():
            return validate_fields(fields, confirmation)

        try:
            reply = self._request_field_evidence(title, fields, request.text)
        except VolgatechError:
            extracted = validate_fields(fields, confirmation)
            extracted.notice = FIELD_EXTRACTION_FAILED
            return extracted

        confirmation.values, source_lines = extract_verified_values(reply, fields, request.text)
        extracted = validate_fields(fields, confirmation)
        extracted.source_lines = source_lines
        return extracted

    def _request_field_evidence(self, title: str, fields: list[TemplateField], text: str) -> dict:
        """Запрашивает значения полей вместе с подтверждающими цитатами OCR."""
        descriptions = [field.model_dump(exclude={"default"}) for field in fields]
        context = [{"template_title": title, "fields": descriptions}, text]
        return self.model.request_json(FIELD_EXTRACTION_INSTRUCTION, context, ExtractionResponse.model_json_schema())
