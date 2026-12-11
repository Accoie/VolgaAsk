import os
import ssl
from pathlib import Path
from uuid import uuid4

import httpx
from dotenv import load_dotenv

MISSING_GIGACHAT_CREDENTIALS = "Задай GIGACHAT_CREDENTIALS для доступа к GigaChat."
GIGACHAT_TIMEOUT = "Истекло время ожидания GigaChat."
GIGACHAT_HTTP_ERROR = "GigaChat вернул HTTP {status}."
GIGACHAT_CONNECTION_FAILED = "Не удалось установить защищённое соединение с GigaChat."
GIGACHAT_INVALID_RESPONSE = "GigaChat вернул некорректный ответ."
GIGACHAT_MISSING_TOKEN = "GigaChat не выдал токен."
GIGACHAT_EMPTY_TEXT = "GigaChat вернул пустой текст."
GIGACHAT_GENERATION_STOPPED = "GigaChat: {detail} finish_reason={reason!r}."
GIGACHAT_TOKEN_LIMIT_EXHAUSTED = "GigaChat исчерпал лимит и при повторном запросе (8192 токена, finish_reason=length)."
GIGACHAT_UNKNOWN_STOP_REASON = "Неизвестная причина остановки."
GIGACHAT_STOP_REASONS = {
    "blacklist": "Сработали тематические ограничения сервиса.",
    "function_call": "Модель запросила вызов функции.",
    "error": "Модель сообщила об ошибке генерации.",
}

AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
API_URL = "https://api.giga.chat/v1"


class GigaChatError(Exception):
    """Ошибка API GigaChat."""


class GigaChatProvider:
    def __init__(self, instruction: str,
                 transport: httpx.BaseTransport | None = None):
        """Настраивает транспорт GigaChat."""
        self.instruction = instruction
        self.transport = transport

    def generate(self, text: str) -> str:
        """Генерирует текстовый ответ на запрос."""
        load_dotenv(Path.cwd() / ".env", override=False)
        credentials = os.getenv("GIGACHAT_CREDENTIALS")
        if not credentials:
            raise GigaChatError(MISSING_GIGACHAT_CREDENTIALS)
        try:
            tls = ssl.create_default_context(cafile=os.getenv("GIGACHAT_CA_BUNDLE"))
            with httpx.Client(verify=tls, transport=self.transport, timeout=60, trust_env=False) as client:
                self._authorize(client, credentials)
                return self._generate_response(client, text)
        except httpx.TimeoutException:
            raise GigaChatError(GIGACHAT_TIMEOUT) from None
        except httpx.HTTPStatusError as error:
            raise GigaChatError(GIGACHAT_HTTP_ERROR.format(status=error.response.status_code)) from None
        except (httpx.RequestError, OSError):
            raise GigaChatError(GIGACHAT_CONNECTION_FAILED) from None
        except (ValueError, TypeError, KeyError, IndexError):
            raise GigaChatError(GIGACHAT_INVALID_RESPONSE) from None

    @staticmethod
    def _authorize(client: httpx.Client, credentials: str) -> None:
        """Получает токен доступа к GigaChat."""
        response = client.post(
            AUTH_URL, headers={"Authorization": f"Basic {credentials}", "RqUID": str(uuid4()), "Accept": "application/json"},
            data={"scope": os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")},
        )
        token = response.raise_for_status().json()["access_token"]
        if not isinstance(token, str) or not token.strip():
            raise GigaChatError(GIGACHAT_MISSING_TOKEN)
        client.headers["Authorization"] = f"Bearer {token}"

    def _generate_response(self, client: httpx.Client, text: str) -> str:
        """Формирует запрос на генерацию ответа."""
        payload = {
            "function_call": "none",
            "model": os.getenv("GIGACHAT_MODEL", "GigaChat"),
            "messages": [
                {"role": "system", "content": self.instruction},
                {"role": "user", "content": text},
            ],
            "temperature": 0.001,
        }
        return self._request_completion(client, payload)

    @staticmethod
    def _request_completion(client: httpx.Client, payload: dict) -> str:
        """Запрашивает ответ и повышает лимит при обрыве по длине."""
        for limit in (4096, 8192):
            response = client.post(API_URL + "/chat/completions", json={**payload, "max_tokens": limit})
            choice = response.raise_for_status().json()["choices"][0]
            reason = choice.get("finish_reason")
            if reason == "stop":
                content = choice["message"].get("content")
                if not isinstance(content, str) or not content.strip():
                    raise GigaChatError(GIGACHAT_EMPTY_TEXT)
                return content.strip()
            if reason != "length":
                detail = GIGACHAT_STOP_REASONS.get(reason, GIGACHAT_UNKNOWN_STOP_REASON)
                raise GigaChatError(GIGACHAT_GENERATION_STOPPED.format(detail=detail, reason=reason))
        raise GigaChatError(GIGACHAT_TOKEN_LIMIT_EXHAUSTED)
