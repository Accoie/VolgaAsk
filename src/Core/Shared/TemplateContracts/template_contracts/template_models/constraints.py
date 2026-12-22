import re
from typing import Self

from pydantic import BaseModel, Field, model_validator


class FieldConstraints(BaseModel):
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
