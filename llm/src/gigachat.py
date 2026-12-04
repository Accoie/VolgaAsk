import os
import ssl
from pathlib import Path
from uuid import uuid4

import httpx
from dotenv import load_dotenv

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
            raise GigaChatError("Задай GIGACHAT_CREDENTIALS для доступа к GigaChat.")
        try:
            tls = ssl.create_default_context(cafile=os.getenv("GIGACHAT_CA_BUNDLE"))
            with httpx.Client(verify=tls, transport=self.transport, timeout=60, trust_env=False) as client:
                self._authorize(client, credentials)
                return self._generate_response(client, text)
        except httpx.TimeoutException:
            raise GigaChatError("Истекло время ожидания GigaChat.") from None
        except httpx.HTTPStatusError as error:
            raise GigaChatError(f"GigaChat вернул HTTP {error.response.status_code}.") from None
        except (httpx.RequestError, OSError):
            raise GigaChatError("Не удалось установить защищённое соединение с GigaChat.") from None
        except (ValueError, TypeError, KeyError, IndexError):
            raise GigaChatError("GigaChat вернул некорректный ответ.") from None

    @staticmethod
    def _authorize(client: httpx.Client, credentials: str) -> None:
        """Получает токен доступа к GigaChat."""
        response = client.post(
            AUTH_URL, headers={"Authorization": f"Basic {credentials}", "RqUID": str(uuid4()), "Accept": "application/json"},
            data={"scope": os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")},
        )
        token = response.raise_for_status().json()["access_token"]
        if not isinstance(token, str) or not token.strip():
            raise GigaChatError("GigaChat не выдал токен.")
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
        reasons = {
            "blacklist": "Сработали тематические ограничения сервиса.",
            "function_call": "Модель запросила вызов функции.",
            "error": "Модель сообщила об ошибке генерации.",
        }
        for limit in (4096, 8192):
            response = client.post(API_URL + "/chat/completions", json={**payload, "max_tokens": limit})
            choice = response.raise_for_status().json()["choices"][0]
            reason = choice.get("finish_reason")
            if reason == "stop":
                content = choice["message"].get("content")
                if not isinstance(content, str) or not content.strip():
                    raise GigaChatError("GigaChat вернул пустой текст.")
                return content.strip()
            if reason != "length":
                detail = reasons.get(reason, "Неизвестная причина остановки.")
                raise GigaChatError(f"GigaChat: {detail} finish_reason={reason!r}.")
        raise GigaChatError("GigaChat исчерпал лимит и при повторном запросе (8192 токена, finish_reason=length).")
