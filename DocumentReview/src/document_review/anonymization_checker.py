import re

from pydantic import BaseModel, StrictBool

from llm.base import BaseLLMProvider

from .document_utils import paragraphs
from .prompts import ANONYMIZATION_CHECK_PROMPT
from .schemas import CheckResult, ReviewError

MAX_COMPARISON_BATCH_CHARS = 10_000
MAX_COMPARISON_BATCH_PAIRS = 24
CONTACT = re.compile(
    r"[\w.+-]+@[\w.-]+\.[A-Za-zА-Яа-я]{2,}"
    r"|(?<![\w+])(?:\+7[ .-]*|8[ .-]+|8(?=\())(?:\(\d{3}\)|\d{3})"
    r"[ .-]*\d{3}[ .-]*\d{2}[ .-]*\d{2}(?!\w)"
)


class LeakAssessment(BaseModel):
    reason: str
    has_leak: StrictBool
    content_changed: StrictBool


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
        if size + length > MAX_COMPARISON_BATCH_CHARS or len(batch) >= MAX_COMPARISON_BATCH_PAIRS:
            yield batch
            batch, size = [], 0
        batch.append({"original": source, "anonymized": result})
        size += length
    if batch:
        yield batch


class AnonymizationChecker:
    def __init__(self, model: BaseLLMProvider):
        """Подключает модель повторной проверки."""
        self.model = model

    def check(self, original: bytes, copy: bytes) -> CheckResult:
        """Повторно проверяет готовую копию перед передачей."""
        before, after = paragraphs(original), paragraphs(copy)
        if identifiers(before) & identifiers(after):
            return CheckResult(safe=False)
        for batch in comparison_batches(before, after):
            try:
                raw = self.model.request_json(ANONYMIZATION_CHECK_PROMPT, batch, LeakAssessment.model_json_schema())
                assessment = LeakAssessment.model_validate(raw)
            except ValueError:
                raise ReviewError("Модель Волгатеха не подтвердила результат повторной проверки.") from None
            if assessment.has_leak or assessment.content_changed:
                return CheckResult(safe=False)
        return CheckResult(safe=True)
