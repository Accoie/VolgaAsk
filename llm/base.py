from abc import ABC, abstractmethod
from typing import Protocol


class BaseLLMProvider(ABC):
    @abstractmethod
    def request_json(self, instruction: str, message: str | list, schema: dict) -> dict:
        """Получает структурированный ответ модели."""


class LLMGateway(Protocol):
    def review(self, text: str) -> str:
        """Анализирует текст проверенной обезличенной копии."""
        ...
