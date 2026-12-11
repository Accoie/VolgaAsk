from typing import Self

from pydantic import AliasChoices, BaseModel, Field, model_validator

from .field import TemplateField
from .types import Identifier, Text

INVALID_FIELD_KEYS = "Повторяющиеся или служебные ключи"


class TemplateChoice(BaseModel):
    id: Identifier
    title: Text = Field(validation_alias=AliasChoices("title", "name"))
    description: Text
    aliases: list[Text] = Field(default_factory=list)


class DocumentTemplate(TemplateChoice):
    fields: list[TemplateField] = Field(min_length=1)
    protected_fields: list[Identifier] = Field(default_factory=list)
    content: bytes | None = Field(default=None, exclude=True)

    @model_validator(mode="after")
    def check_keys(self) -> Self:
        """Проверяет ключи и служебные поля."""
        keys = {field.key for field in self.fields}
        if len(keys) != len(self.fields) or keys.intersection(self.protected_fields):
            raise ValueError(INVALID_FIELD_KEYS)
        return self
