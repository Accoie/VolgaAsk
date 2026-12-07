from typing import Annotated

from pydantic import BaseModel, Field, StrictBool, StrictInt, StrictStr

from document_generator.templates.schemas import Identifier, TemplateField

MAX_TEXT_LENGTH = 60_000
Value = StrictStr | StrictInt | StrictBool | None


class TextBlock(BaseModel):
    text: str
    confidence: float
    corners: list[tuple[int, int]]


class PublishedTemplate(BaseModel):
    id: Identifier
    revision: int
    title: str


class ExtractionRequest(BaseModel):
    template_id: Identifier
    revision: int = Field(gt=0)
    text: Annotated[str, Field(max_length=MAX_TEXT_LENGTH)]


class Confirmation(BaseModel):
    template_id: Identifier
    revision: int = Field(gt=0)
    values: dict[str, Value]


class ExtractedFields(Confirmation):
    fields: list[TemplateField]
    errors: dict[str, str]
    source_lines: dict[str, list[int]] = Field(default_factory=dict)
    notice: str = ""


class RecognitionResult(BaseModel):
    templates: list[PublishedTemplate]
    blocks: list[TextBlock]
    extracted: ExtractedFields | None
    notice: str = ""


class TemplateSelection(BaseModel):
    template_id: str | None


class FieldEvidence(BaseModel):
    key: str
    value: StrictStr | StrictInt | StrictBool
    evidence: str


class ExtractionResponse(BaseModel):
    items: list[FieldEvidence]
