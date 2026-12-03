import re

from typing import get_args, cast

from llm.volgatech import VolgatechError, VolgatechProvider, VolgatechInvalidResponse

from .prompts import ANONYMIZATION_CHECK_PROMPT, CHECK_RETRY
from .schemas import CheckResult, CheckVerdict, ReviewError

MAX_COMPARISON_BATCH_CHARS = 20_000
CONTACT = re.compile(
    r"[\w.+-]+@[\w.-]+\.[A-Za-zА-Яа-я]{2,}"
    r"|(?<![\w+])(?:\+7[ .-]*|8[ .-]+|8(?=\())(?:\(\d{3}\)|\d{3})"
    r"[ .-]*\d{3}[ .-]*\d{2}[ .-]*\d{2}(?!\w)"
)


def identifiers(texts: list[str]) -> set[str]:
    """Собирает адреса и номера без различий в оформлении."""
    result = set()
    for text in texts:
        for match in CONTACT.finditer(text):
            value = match.group()
            if "@" in value:
                result.add(value.casefold())
            else:
                result.add("7" + "".join(char for char in value if char.isdigit())[1:])
    return result


def comparison_batches(before: list[str], after: list[str]):
    """Сопоставляет абзацы в пределах контекста модели."""
    if len(before) != len(after) or not any(text.strip() for text in after):
        raise ReviewError("Не удалось сопоставить текст для повторной проверки.")
    batch, size = [], 0
    for source, result in zip(before, after):
        length = len(source) + len(result)
        if not length:
            continue
        if length > MAX_COMPARISON_BATCH_CHARS:
            raise ReviewError("Абзац слишком длинный для повторной проверки.")
        if size + length > MAX_COMPARISON_BATCH_CHARS:
            yield batch
            batch, size = [], 0
        batch.append({"original": source, "anonymized": result})
        size += length
    if batch:
        yield batch


class AnonymizationChecker:
    def __init__(self, model: VolgatechProvider):
        """Подключает модель повторной проверки."""
        self.model = model

    def check(self, before: list[str], after: list[str]) -> CheckResult:
        """Повторно проверяет готовую копию перед передачей."""
        if identifiers(before) & identifiers(after):
            return CheckResult(safe=False, verdict="leak")
        for batch in comparison_batches(before, after):
            verdict = self._assess(batch)
            if verdict != "safe":
                return CheckResult(safe=False, verdict=verdict)
        return CheckResult(safe=True, verdict="safe")

    def _assess(self, batch: list[dict[str, str]]) -> CheckVerdict:
        """Проверяет вердикт модели перед отправкой."""
        schema = {"type": "object", "properties": {"verdict": {"enum": list(get_args(CheckVerdict))}},
                  "required": ["verdict"], "additionalProperties": False}
        for prompt in (ANONYMIZATION_CHECK_PROMPT, ANONYMIZATION_CHECK_PROMPT + CHECK_RETRY):
            try:
                verdict = self.model.request_json(prompt, batch, schema).get("verdict")
            except VolgatechInvalidResponse:
                continue
            except VolgatechError as error:
                raise ReviewError(str(error)) from error
            if verdict in get_args(CheckVerdict):
                return cast(CheckVerdict, verdict)
        return "uncertain"
