from typing import Self

from pydantic import AliasChoices, BaseModel, Field, model_validator

from .constraints import FieldConstraints
from .types import FieldType, FieldValue, Identifier, Text

MISSING_CHOICE_OPTIONS = "Для поля выбора нужны варианты"
OPTIONS_REQUIRE_CHOICE = "Варианты доступны только для поля выбора"
DUPLICATE_CHOICE_OPTIONS = "Варианты выбора повторяются"


class TemplateField(BaseModel):
    key: Identifier = Field(validation_alias=AliasChoices("key", "name"))
    label: Text | None = None
    type: FieldType
    required: bool = True
    question: Text | None = None
    options: list[Text] = Field(default_factory=list)
    constraints: FieldConstraints = Field(default_factory=FieldConstraints)
    default: FieldValue | None = None
    validation_hint: str = ""

    @model_validator(mode="after")
    def check_options(self) -> Self:
        """Проверяет варианты выбора."""
        options = {value.casefold() for value in self.options}
        if self.type == FieldType.CHOICE and not options:
            raise ValueError(MISSING_CHOICE_OPTIONS)
        if self.type != FieldType.CHOICE and options:
            raise ValueError(OPTIONS_REQUIRE_CHOICE)
        if len(options) != len(self.options):
            raise ValueError(DUPLICATE_CHOICE_OPTIONS)
        return self

    @property
    def caption(self) -> str:
        """Возвращает название поля для диалога."""
        return self.label or self.key
