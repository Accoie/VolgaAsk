from pydantic import BaseModel, ConfigDict, Field

from ..document_templates.models import FieldConstraints, Edit, FieldType, Identifier, Text


class ComponentInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=160)
    required: bool = True
    question: str | None = Field(default=None, max_length=500)
    type: FieldType | None = None
    options: list[Text] | None = Field(default=None, max_length=100)
    constraints: FieldConstraints | None = None


class FieldSettings(ComponentInput):
    key: Identifier


class TemplateInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=500)
    revision: int = Field(ge=0)
    edits: list[Edit] = Field(max_length=2000)
    fields: list[FieldSettings] = Field(default_factory=list, max_length=500)
