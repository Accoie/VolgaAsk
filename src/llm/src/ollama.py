import json
import os
from http.client import HTTPConnection, HTTPException
from ipaddress import ip_address
from urllib.parse import urlsplit

from .base import BaseLLMProvider

LOCAL_OLLAMA_ADDRESS_REQUIRED = "Укажи локальный HTTP-адрес Ollama."
REMOTE_OLLAMA_FORBIDDEN = "Ollama должна работать на локальном компьютере."
OLLAMA_INVALID_RESPONSE = "Модель вернула неполный или некорректный ответ."
OLLAMA_HTTP_ERROR = "Ollama вернула HTTP {status}."
OLLAMA_TIMEOUT = "Истекло время ожидания ответа Ollama."
OLLAMA_UNAVAILABLE = "Не удалось получить ответ локальной Ollama."


class OllamaTimeout(ValueError):
    """Истекло время ожидания локальной модели."""


class OllamaProvider(BaseLLMProvider):
    def __init__(self, *, num_ctx: int | None = 8192, num_predict: int | None = None, timeout: int = 120):
        """Читает настройки локальной Ollama."""
        host = urlsplit(os.getenv("OLLAMA_HOST", "http://localhost:11434"))
        if host.scheme != "http" or not host.hostname:
            raise ValueError(LOCAL_OLLAMA_ADDRESS_REQUIRED)
        compose = host.hostname == "ollama" and os.getenv("TRUST_COMPOSE_OLLAMA") == "1"
        if not compose and host.hostname != "localhost" and not ip_address(host.hostname).is_loopback:
            raise ValueError(REMOTE_OLLAMA_FORBIDDEN)
        self.host = host.hostname
        self.port = host.port or 11434
        self.timeout = timeout
        self.model = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
        self.options = {"temperature": 0}
        if num_ctx is not None:
            self.options["num_ctx"] = num_ctx
        if num_predict is not None:
            self.options["num_predict"] = num_predict

    def request_json(self, instruction: str, message: str | list, schema: dict) -> dict:
        """Получает структурированный ответ локальной модели."""
        payload = {
            "model": self.model, "format": schema, "stream": False,
            "options": self.options,
            "messages": [
                {"role": "system", "content": instruction},
                {"role": "user", "content": message if isinstance(message, str) else json.dumps(message, ensure_ascii=False)},
            ],
        }
        response = self._request(payload)
        try:
            if not response["done"] or response.get("done_reason") == "length":
                raise ValueError
            result = json.loads(response["message"]["content"])
            if not isinstance(result, dict):
                raise ValueError
            return result
        except (ValueError, TypeError, KeyError):
            raise ValueError(OLLAMA_INVALID_RESPONSE) from None

    def _request(self, payload: dict) -> dict:
        """Отправляет текст в локальную модель."""
        connection = HTTPConnection(self.host, self.port, timeout=self.timeout)
        try:
            connection.request("POST", "/api/chat", json.dumps(payload), {"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError(OLLAMA_HTTP_ERROR.format(status=response.status))
            return json.loads(response.read())
        except TimeoutError:
            raise OllamaTimeout(OLLAMA_TIMEOUT) from None
        except (HTTPException, OSError):
            raise ValueError(OLLAMA_UNAVAILABLE) from None
        finally:
            connection.close()
