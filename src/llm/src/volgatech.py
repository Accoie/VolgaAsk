import json
import os
import re
from collections.abc import AsyncIterator, Iterator

import httpx

from .base import BaseLLMProvider

VOLGATECH_TIMEOUT = "Модель Волгатеха не успела ответить."
VOLGATECH_UNAVAILABLE = "API Волгатеха недоступен."
VOLGATECH_INVALID_JSON = "Модель Волгатеха вернула некорректный JSON."
VOLGATECH_INCOMPLETE_STREAM = "Поток Волгатеха завершился без подтверждения."
VOLGATECH_INVALID_STREAM = "API Волгатеха вернул некорректный поток."
MISSING_VOLGATECH_API_KEY = "Не задан ключ API Волгатеха."
VOLGATECH_AUTH_FAILED = "Волгатех отклонил авторизацию (HTTP {status})."
VOLGATECH_HTTP_ERROR = "API Волгатеха вернул HTTP {status}."
VOLGATECH_GENERATION_INTERRUPTED = "Волгатех прервал генерацию."


class VolgatechError(ValueError):
    """Ошибка обращения к модели Волгатеха."""


class VolgatechTimeout(VolgatechError):
    """Истекло время ожидания модели Волгатеха."""


class VolgatechInvalidResponse(VolgatechError):
    """Модель вернула ответ в неожиданном формате."""


class VolgatechProvider(BaseLLMProvider):
    def __init__(self, *, model: str | None = None, timeout: int = 180, think: bool = False,
                 structured_output: bool = False):
        """Читает параметры API Волгатеха."""
        base_url = os.getenv("VOLGATECH_BASE_URL", "https://aiweb.volgatech.net/api").rstrip("/")
        self.endpoint = base_url + "/chat/completions"
        self.model = model or os.getenv("VOLGATECH_MODEL", "qwen3.5:27b")
        self.timeout = timeout
        self.think = think
        self.structured_output = structured_output

    @classmethod
    def for_recognition(cls) -> "VolgatechProvider":
        """Выбирает модель для определения бланка и извлечения полей из текста OCR."""
        return cls(model=os.getenv("VOLGATECH_RECOGNITION_MODEL") or "qwen3.5:27b")

    @classmethod
    def for_documents(cls, *, think: bool = True, structured_output: bool = False) -> "VolgatechProvider":
        """Подключает модель для обработки документов."""
        return cls(model=os.getenv("VOLGATECH_DOCUMENT_MODEL") or "deepseek-r1:8b", timeout=360,
                   think=think, structured_output=structured_output)

    def request_json(self, instruction: str, message: str | list, schema: dict) -> dict:
        """Запрашивает JSON по описанной в промпте схеме."""
        if not self.structured_output:
            instruction += "\nВерни только объект JSON по этой схеме:\n" + json.dumps(schema, ensure_ascii=False)
        if not isinstance(message, str):
            message = json.dumps(message, ensure_ascii=False)
        payload = {"model": self.model, "temperature": 0, "stream": True, "params": {"think": self.think},
                   "messages": [{"role": "system", "content": instruction}, {"role": "user", "content": message}]}
        if self.structured_output:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "result", "schema": schema, "strict": True},
            }
        try:
            content = self._collect_completion(payload).strip()
            content = re.sub(r"^<think>.*?</think>\s*", "", content, flags=re.DOTALL)
            content = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", content, flags=re.IGNORECASE)
            result = json.loads(content)
            if not isinstance(result, dict):
                raise ValueError
            return result
        except httpx.TimeoutException as error:
            raise VolgatechTimeout(VOLGATECH_TIMEOUT) from error
        except httpx.RequestError as error:
            raise VolgatechError(VOLGATECH_UNAVAILABLE) from error
        except VolgatechError:
            raise
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as error:
            raise VolgatechInvalidResponse(VOLGATECH_INVALID_JSON) from error

    def _collect_completion(self, payload: dict) -> str:
        """Собирает фрагменты завершённого ответа Chat Completions."""
        with httpx.stream("POST", self.endpoint, headers=self._headers(), json=payload, timeout=self.timeout) as response:
            self._check(response)
            if response.headers.get("content-type", "").startswith("application/json"):
                response.read()
                return response.json()["choices"][0]["message"]["content"]
            parts = []
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line.removeprefix("data:").strip()
                if data == "[DONE]":
                    return "".join(parts)
                parts.extend(completion_deltas(data))
        raise VolgatechInvalidResponse(VOLGATECH_INCOMPLETE_STREAM)

    async def stream(self, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        """Читает текст ответа из событий Chat Completions."""
        payload = {"model": self.model, "messages": messages, "stream": True,
                   "temperature": 0.1, "params": {"think": False}}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream("POST", self.endpoint, headers=self._headers(), json=payload) as response:
                    self._check(response)
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line.removeprefix("data:").strip()
                        if data == "[DONE]":
                            return
                        for text in completion_deltas(data):
                            yield text
            raise VolgatechError(VOLGATECH_INCOMPLETE_STREAM)
        except httpx.RequestError as error:
            raise VolgatechError(VOLGATECH_UNAVAILABLE) from error
        except VolgatechError:
            raise
        except (ValueError, TypeError, AttributeError) as error:
            raise VolgatechError(VOLGATECH_INVALID_STREAM) from error

    def _headers(self) -> dict[str, str]:
        """Добавляет ключ к запросу."""
        key = os.getenv("VOLGATECH_API_KEY", "").strip()
        if not key:
            raise VolgatechError(MISSING_VOLGATECH_API_KEY)
        return {"Authorization": f"Bearer {key}"}

    @staticmethod
    def _check(response: httpx.Response) -> None:
        """Сообщает о статусе без содержимого запроса."""
        if response.status_code in {401, 403}:
            raise VolgatechError(VOLGATECH_AUTH_FAILED.format(status=response.status_code))
        if not response.is_success:
            raise VolgatechError(VOLGATECH_HTTP_ERROR.format(status=response.status_code))


def completion_deltas(data: str) -> Iterator[str]:
    """Читает фрагменты ответа из одного SSE-события."""
    event = json.loads(data)
    if event.get("error"):
        raise VolgatechError(VOLGATECH_GENERATION_INTERRUPTED)
    for choice in event.get("choices", []):
        text = choice.get("delta", {}).get("content")
        if text:
            yield text
