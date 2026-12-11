import re
from typing import Self

from pydantic import BaseModel, Field, model_validator

INVALID_CONSTRAINT_RANGE = "Неверный диапазон"
INVALID_CONSTRAINT_PATTERN = "Некорректное регулярное выражение"


class FieldConstraints(BaseModel):
    min: int | None = None
    max: int | None = None
    pattern: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def check_range(self) -> Self:
        """Проверяет границы диапазона."""
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(INVALID_CONSTRAINT_RANGE)
        if self.pattern:
            try:
                re.compile(self.pattern)
            except re.error as error:
                raise ValueError(INVALID_CONSTRAINT_PATTERN) from error
        return self
