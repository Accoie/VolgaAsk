import json
import re
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager

import httpx
from pydantic import HttpUrl, SecretStr
from pydantic_settings import SettingsConfigDict
from volgaask_settings import EnvironmentOptions

from .base import BaseLLMProvider

DOCUMENT_TIMEOUT_SECONDS = 360
VOLGATECH_UNAVAILABLE = "API Волгатеха недоступен."
VOLGATECH_INCOMPLETE_STREAM = "Поток Волгатеха завершился без подтверждения."


class VolgatechOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="VOLGATECH_", frozen=True, hide_input_in_errors=True)

    base_url: HttpUrl
    api_key: SecretStr = SecretStr("")
    model: str = ""
    recognition_model: str | None = None
    document_model: str | None = None


class VolgatechError(ValueError):
    """Ошибка обращения к модели Волгатеха."""


class VolgatechTimeoutError(VolgatechError):
    """Истекло время ожидания модели Волгатеха."""


class VolgatechInvalidResponseError(VolgatechError):
    """Модель вернула ответ в неожиданном формате."""


class VolgatechProvider(BaseLLMProvider):
    def __init__(
        self,
        *,
        model: str | None = None,
        timeout: int = 180,
        think: bool = False,
        structured_output: bool = False,
        options: VolgatechOptions | None = None,
    ):
        """Читает параметры API Волгатеха."""
        settings = options or VolgatechOptions.from_environment()
        self._api_key = settings.api_key
        base_url = str(settings.base_url).rstrip("/")
        self.endpoint = base_url + "/chat/completions"
        self.model = model or settings.model
        self.timeout = timeout
        self.think = think
        self.structured_output = structured_output

    @classmethod
    def for_recognition(cls) -> "VolgatechProvider":
        """Выбирает модель для определения бланка и извлечения полей из текста OCR."""
        options = VolgatechOptions.from_environment()
        return cls(model=options.recognition_model, options=options)

    @classmethod
    def for_anonymization(cls) -> "VolgatechProvider":
        return cls(timeout=DOCUMENT_TIMEOUT_SECONDS, structured_output=True)

    @classmethod
    def for_documents(cls, *, think: bool = True, structured_output: bool = False) -> "VolgatechProvider":
        """Подключает модель для обработки документов."""
        options = VolgatechOptions.from_environment()
        return cls(
            model=options.document_model,
            options=options,
            timeout=DOCUMENT_TIMEOUT_SECONDS,
            think=think,
            structured_output=structured_output,
        )

    def request_json(self, instruction: str, message: str | list, schema: dict) -> dict:
        """Запрашивает JSON по описанной в промпте схеме."""
        payload = self._build_json_payload(instruction, message, schema)
        with json_request_errors():
            return parse_json_completion(self._collect_completion(payload))

    async def request_json_async(self, instruction: str, message: str | list, schema: dict) -> dict:
        """Получает структурированный ответ асинхронно."""
        payload = self._build_json_payload(instruction, message, schema)
        with json_request_errors():
            content = await self._collect_completion_async(payload)
            return parse_json_completion(content)

    def _build_json_payload(self, instruction: str, message: str | list, schema: dict) -> dict:
        if not self.structured_output:
            instruction += "\nВерни только объект JSON по этой схеме:\n" + json.dumps(schema, ensure_ascii=False)
        if not isinstance(message, str):
            message = json.dumps(message, ensure_ascii=False)
        payload = {
            "model": self.model,
            "temperature": 0,
            "stream": True,
            "params": {"think": self.think},
            "messages": [{"role": "system", "content": instruction}, {"role": "user", "content": message}],
        }
        if self.structured_output:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "result", "schema": schema, "strict": True},
            }
        return payload

    def _collect_completion(self, payload: dict) -> str:
        """Собирает фрагменты завершённого ответа Chat Completions."""
        with httpx.stream(
            "POST", self.endpoint, headers=self._build_request_headers(), json=payload, timeout=self.timeout
        ) as response:
            self._validate_http_response(response)
            if response.headers.get("content-type", "").startswith("application/json"):
                response.read()
                return extract_completion_content(response.json())
            parts = []
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                event_payload = line.removeprefix("data:").strip()
                if event_payload == "[DONE]":
                    return "".join(parts)
                parts.extend(iter_completion_deltas(event_payload))
        raise VolgatechInvalidResponseError(VOLGATECH_INCOMPLETE_STREAM)

    async def _collect_completion_async(self, payload: dict) -> str:
        async with (
            httpx.AsyncClient(timeout=self.timeout) as client,
            client.stream("POST", self.endpoint, headers=self._build_request_headers(), json=payload) as response,
        ):
            self._validate_http_response(response)
            if response.headers.get("content-type", "").startswith("application/json"):
                await response.aread()
                return extract_completion_content(response.json())
            parts = []
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                event_payload = line.removeprefix("data:").strip()
                if event_payload == "[DONE]":
                    return "".join(parts)
                parts.extend(iter_completion_deltas(event_payload))
        raise VolgatechInvalidResponseError(VOLGATECH_INCOMPLETE_STREAM)

    async def stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        """Читает текст ответа из событий Chat Completions."""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "temperature": 0.1,
            "params": {"think": False},
        }
        try:
            async with (
                httpx.AsyncClient(timeout=self.timeout) as client,
                client.stream("POST", self.endpoint, headers=self._build_request_headers(), json=payload) as response,
            ):
                self._validate_http_response(response)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    event_payload = line.removeprefix("data:").strip()
                    if event_payload == "[DONE]":
                        return
                    for text in iter_completion_deltas(event_payload):
                        yield text
            raise VolgatechError(VOLGATECH_INCOMPLETE_STREAM)
        except httpx.RequestError as error:
            raise VolgatechError(VOLGATECH_UNAVAILABLE) from error
        except VolgatechError:
            raise
        except (ValueError, TypeError, AttributeError) as error:
            raise VolgatechError("API Волгатеха вернул некорректный поток.") from error

    def _build_request_headers(self) -> dict[str, str]:
        """Добавляет ключ к запросу."""
        if not self.model.strip():
            raise VolgatechError("Не задана модель Волгатеха.")
        key = self._api_key.get_secret_value().strip()
        if not key:
            raise VolgatechError("Не задан ключ API Волгатеха.")
        return {"Authorization": f"Bearer {key}"}

    @staticmethod
    def _validate_http_response(response: httpx.Response) -> None:
        """Сообщает о статусе без содержимого запроса."""
        if response.status_code in {401, 403}:
            raise VolgatechError(f"Волгатех отклонил авторизацию (HTTP {response.status_code}).")
        if not response.is_success:
            raise VolgatechError(f"API Волгатеха вернул HTTP {response.status_code}.")


@contextmanager
def json_request_errors() -> Iterator[None]:
    try:
        yield
    except httpx.TimeoutException as error:
        raise VolgatechTimeoutError("Модель Волгатеха не успела ответить.") from error
    except httpx.RequestError as error:
        raise VolgatechError(VOLGATECH_UNAVAILABLE) from error
    except VolgatechError:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as error:
        raise VolgatechInvalidResponseError("Модель Волгатеха вернула некорректный JSON.") from error


def parse_json_completion(content: str) -> dict:
    content = re.sub(r"^<think>.*?</think>\s*", "", content.strip(), flags=re.DOTALL)
    content = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", content, flags=re.IGNORECASE)
    result = json.loads(content)
    if not isinstance(result, dict):
        raise ValueError
    return result


def validate_finish_reason(choice: dict) -> None:
    """Часть серверов передаёт только [DONE] без отдельной причины завершения."""
    reason = choice.get("finish_reason")
    if reason is not None and reason != "stop":
        raise VolgatechInvalidResponseError("Модель Волгатеха не завершила ответ.")


def extract_completion_content(response: dict) -> str:
    choice = response["choices"][0]
    validate_finish_reason(choice)
    return choice["message"]["content"]


def iter_completion_deltas(event_payload: str) -> Iterator[str]:
    """Читает фрагменты ответа из одного SSE-события."""
    event = json.loads(event_payload)
    if event.get("error"):
        raise VolgatechError("Волгатех прервал генерацию.")
    for choice in event.get("choices", []):
        validate_finish_reason(choice)
        text = choice.get("delta", {}).get("content")
        if text:
            yield text
