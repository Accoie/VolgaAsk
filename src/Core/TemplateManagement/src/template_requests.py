from pydantic import BaseModel, ConfigDict, Field, field_validator

from template_contracts.template_models import FieldConstraints, Edit, FieldType, Identifier, Text


class ComponentInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    profile_key: Identifier | None = None
    label: str = Field(min_length=1, max_length=160)
    required: bool = True
    description: str | None = Field(default=None, max_length=500)
    type: FieldType | None = None
    options: list[Text] | None = Field(default=None, max_length=100)
    constraints: FieldConstraints | None = None

    @field_validator("profile_key", mode="before")
    @classmethod
    def clear_source(cls, value):
        """Пустой пункт списка отключает ранее назначенный источник."""
        return None if value == "" else value


class FieldSettings(ComponentInput):
    key: Identifier


class TemplateInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=500)
    revision: int = Field(ge=0)
    edits: list[Edit] = Field(max_length=2000)
    fields: list[FieldSettings] = Field(default_factory=list, max_length=500)


class ArchiveVersion(BaseModel):
    template_id: str = Field(alias="templateId", min_length=1, max_length=255)
    revision: int = Field(ge=1)
