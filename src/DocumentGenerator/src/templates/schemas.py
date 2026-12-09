import re
from enum import StrEnum
from typing import Annotated, Self

from pydantic import AliasChoices, BaseModel, Field, StrictInt, StringConstraints, model_validator

IDENTIFIER_PATTERN = r"^[a-z][a-z0-9_]*$"

Identifier = Annotated[str, StringConstraints(pattern=IDENTIFIER_PATTERN)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
FieldValue = str | StrictInt


class FieldType(StrEnum):
    STRING = "string"
    DATE = "date"
    INTEGER = "integer"
    CHOICE = "choice"


class Bounds(BaseModel):
    min: int | None = None
    max: int | None = None
    pattern: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def check_range(self) -> Self:
        """Проверяет границы диапазона."""
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("Неверный диапазон")
        if self.pattern:
            try:
                re.compile(self.pattern)
            except re.error as error:
                raise ValueError("Некорректное регулярное выражение") from error
        return self


class TemplateField(BaseModel):
    key: Identifier = Field(validation_alias=AliasChoices("key", "name"))
    label: Text | None = None
    type: FieldType
    required: bool = True
    question: Text | None = None
    options: list[Text] = Field(default_factory=list)
    constraints: Bounds = Field(default_factory=Bounds)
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
            raise ValueError("Повторяющиеся или служебные ключи")
        return self
