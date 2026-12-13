from abc import ABC, abstractmethod
from typing import Protocol


class BaseLLMProvider(ABC):
    @abstractmethod
    def request_json(self, instruction: str, message: str | list, schema: dict) -> dict:
        """Получает структурированный ответ модели."""


class LLMGateway(Protocol):
    def generate(self, text: str) -> str:
        """Генерирует текстовый ответ на запрос."""
        ...


class AsyncLLMGateway(Protocol):
    async def generate_async(self, text: str) -> str:
        """Генерирует текстовый ответ асинхронно."""
        ...
