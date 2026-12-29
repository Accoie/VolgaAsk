import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

import httpx
from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict
from volgaask_settings import EnvironmentOptions

GIGACHAT_STOP_REASONS = {
    "blacklist": "Сработали тематические ограничения сервиса.",
    "function_call": "Модель запросила вызов функции.",
    "error": "Модель сообщила об ошибке генерации.",
}

AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
API_URL = "https://api.giga.chat/v1"
TOKEN_LIMITS = (4096, 8192)
_TOKEN_LIMIT_EXHAUSTED = "GigaChat исчерпал лимит и при повторном запросе (8192 токена, finish_reason=length)."


class GigaChatOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="GIGACHAT_", frozen=True, hide_input_in_errors=True)

    credentials: SecretStr = SecretStr("")
    ca_bundle: str | None = None
    model: str = "GigaChat"
    scope: str = "GIGACHAT_API_PERS"


class GigaChatError(Exception):
    """Ошибка API GigaChat."""


class GigaChatProvider:
    def __init__(
        self,
        instruction: str,
        transport: httpx.BaseTransport | None = None,
        *,
        async_transport: httpx.AsyncBaseTransport | None = None,
        options: GigaChatOptions | None = None,
    ):
        """Настраивает транспорт GigaChat."""
        self.options = options or GigaChatOptions.from_environment()
        self.instruction = instruction
        self.transport = transport
        self.async_transport = async_transport

    def generate(self, text: str) -> str:
        """Генерирует текстовый ответ на запрос."""
        with _request_errors():
            tls = ssl.create_default_context(cafile=self.options.ca_bundle)
            with httpx.Client(verify=tls, transport=self.transport, timeout=60, trust_env=False) as client:
                client.headers["Authorization"] = _extract_bearer_token(
                    client.send(_build_token_request(client, self.options))
                )
                payload = self._build_completion_payload(text)
                for limit in TOKEN_LIMITS:
                    response = client.post(API_URL + "/chat/completions", json={**payload, "max_tokens": limit})
                    if (content := _extract_completion_text(response)) is not None:
                        return content
        raise GigaChatError(_TOKEN_LIMIT_EXHAUSTED)

    async def generate_async(self, text: str) -> str:
        """Генерирует текстовый ответ асинхронно."""
        with _request_errors():
            tls = ssl.create_default_context(cafile=self.options.ca_bundle)
            async with httpx.AsyncClient(
                verify=tls, transport=self.async_transport, timeout=60, trust_env=False
            ) as client:
                client.headers["Authorization"] = _extract_bearer_token(
                    await client.send(_build_token_request(client, self.options))
                )
                payload = self._build_completion_payload(text)
                for limit in TOKEN_LIMITS:
                    response = await client.post(API_URL + "/chat/completions", json={**payload, "max_tokens": limit})
                    if (content := _extract_completion_text(response)) is not None:
                        return content
        raise GigaChatError(_TOKEN_LIMIT_EXHAUSTED)

    def _build_completion_payload(self, text: str) -> dict:
        return {
            "function_call": "none",
            "model": self.options.model,
            "messages": [
                {"role": "system", "content": self.instruction},
                {"role": "user", "content": text},
            ],
            "temperature": 0.001,
        }


def _build_token_request(client: httpx.Client | httpx.AsyncClient, options: GigaChatOptions) -> httpx.Request:
    credentials = options.credentials.get_secret_value()
    if not credentials:
        raise GigaChatError("Не заданы данные авторизации GigaChat.")
    return client.build_request(
        "POST",
        AUTH_URL,
        headers={"Authorization": f"Basic {credentials}", "RqUID": str(uuid4()), "Accept": "application/json"},
        data={"scope": options.scope},
    )


def _extract_bearer_token(response: httpx.Response) -> str:
    token = response.raise_for_status().json()["access_token"]
    if not isinstance(token, str) or not token.strip():
        raise GigaChatError("GigaChat не выдал токен.")
    return f"Bearer {token}"


def _extract_completion_text(response: httpx.Response) -> str | None:
    """Возвращает None, если следующий запрос требует большего лимита."""
    choice = response.raise_for_status().json()["choices"][0]
    reason = choice.get("finish_reason")
    if reason == "length":
        return None
    if reason != "stop":
        detail = GIGACHAT_STOP_REASONS.get(reason, "Неизвестная причина остановки.")
        raise GigaChatError(f"GigaChat: {detail} finish_reason={reason!r}.")
    content = choice["message"].get("content")
    if not isinstance(content, str) or not content.strip():
        raise GigaChatError("GigaChat вернул пустой текст.")
    return content.strip()


@contextmanager
def _request_errors() -> Iterator[None]:
    try:
        yield
    except httpx.TimeoutException:
        raise GigaChatError("Истекло время ожидания GigaChat.") from None
    except httpx.HTTPStatusError as error:
        raise GigaChatError(f"GigaChat вернул HTTP {error.response.status_code}.") from None
    except (httpx.RequestError, OSError):
        raise GigaChatError("Не удалось установить защищённое соединение с GigaChat.") from None
    except (ValueError, TypeError, KeyError, IndexError):
        raise GigaChatError("GigaChat вернул некорректный ответ.") from None
