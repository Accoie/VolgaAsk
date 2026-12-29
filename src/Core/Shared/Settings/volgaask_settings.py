from typing import Self

from pydantic_settings import BaseSettings


class EnvironmentOptions(BaseSettings):
    @classmethod
    def from_environment(cls) -> Self:
        """Загружает текущие настройки через источники Pydantic без явных переопределений."""
        return cls()
