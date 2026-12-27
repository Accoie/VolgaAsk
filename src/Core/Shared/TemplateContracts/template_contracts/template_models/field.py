from typing import Self

from pydantic import AliasChoices, BaseModel, Field, model_validator

from .constraints import FieldConstraints
from .types import FieldType, FieldValue, Identifier, Text


class TemplateField(BaseModel):
    key: Identifier = Field(validation_alias=AliasChoices("key", "name"))
    profile_key: Identifier | None = None
    label: Text | None = None
    type: FieldType
    required: bool = True
    description: Text | None = None
    options: list[Text] = Field(default_factory=list)
    constraints: FieldConstraints = Field(default_factory=FieldConstraints)
    default: FieldValue | None = None
    validation_hint: str = ""

    @model_validator(mode="after")
    def check_options(self) -> Self:
        """Проверяет варианты выбора."""
        options = {value.casefold() for value in self.options}
        if self.type == FieldType.CHOICE and not options:
            raise ValueError("Для поля выбора нужны варианты")
        if self.type != FieldType.CHOICE and options:
            raise ValueError("Варианты доступны только для поля выбора")
        if len(options) != len(self.options):
            raise ValueError("Варианты выбора повторяются")
        return self

    @property
    def caption(self) -> str:
        """Возвращает название поля для диалога."""
        return self.label or self.key
