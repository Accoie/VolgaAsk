import re
from collections.abc import Iterator
from typing import cast

from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechError, VolgatechInvalidResponse

from ..instructions.anonymization_check import ANONYMIZATION_CHECK_INSTRUCTION, VERDICT_RETRY_INSTRUCTION
from ..schemas import CHECK_VERDICTS, VERDICT_SCHEMA, CheckResult, CheckVerdict, ReviewError

TEXT_COMPARISON_FAILED = "Не удалось сопоставить текст для повторной проверки."
COMPARISON_PARAGRAPH_TOO_LONG = "Абзац слишком длинный для повторной проверки."

MAX_COMPARISON_BATCH_CHARS = 20_000
CONTACT = re.compile(
    r"[\w.+-]+@[\w.-]+\.[A-Za-zА-Яа-я]{2,}"
    r"|(?<![\w+])(?:\+7[ .-]*|8[ .-]+|8(?=\())(?:\(\d{3}\)|\d{3})"
    r"[ .-]*\d{3}[ .-]*\d{2}[ .-]*\d{2}(?!\w)"
)

class AnonymizationChecker:
    """Проверяет обезличенную копию на утечки и изменения содержания."""

    def __init__(self, model: BaseLLMProvider):
        """Подключает модель повторной проверки."""
        self.model = model

    def check(self, before: list[str], after: list[str]) -> CheckResult:
        """Повторно проверяет готовую копию перед передачей."""
        original_contacts = normalized_contacts(before)
        copy_contacts = normalized_contacts(after)
        has_unchanged_contacts = not original_contacts.isdisjoint(copy_contacts)
        if has_unchanged_contacts:
            return CheckResult(safe=False, verdict="leak")

        for batch in comparison_batches(before, after):
            verdict = self._request_verdict(batch)
            if verdict != "safe":
                return CheckResult(safe=False, verdict=verdict)

        return CheckResult(safe=True, verdict="safe")

    def _request_verdict(self, batch: list[dict[str, str]]) -> CheckVerdict:
        """Повторяет запрос, если модель не вернула допустимый вердикт."""
        prompts = (ANONYMIZATION_CHECK_INSTRUCTION, ANONYMIZATION_CHECK_INSTRUCTION + VERDICT_RETRY_INSTRUCTION)

        for prompt in prompts:
            try:
                response = self.model.request_json(prompt, batch, VERDICT_SCHEMA)
            except VolgatechInvalidResponse:
                continue
            except VolgatechError as error:
                raise ReviewError(str(error)) from error

            verdict = response.get("verdict")
            if verdict in CHECK_VERDICTS:
                return cast(CheckVerdict, verdict)

        return "uncertain"


def comparison_batches(before: list[str], after: list[str]) -> Iterator[list[dict[str, str]]]:
    """Группирует пары абзацев с учётом лимита символов."""
    counts_match = len(before) == len(after)
    copy_has_text = any(text.strip() for text in after)
    if not counts_match or not copy_has_text:
        raise ReviewError(TEXT_COMPARISON_FAILED)

    batch: list[dict[str, str]] = []
    batch_size = 0
    for original, anonymized in zip(before, after, strict=True):
        pair_size = len(original) + len(anonymized)
        if not pair_size:
            continue
        if pair_size > MAX_COMPARISON_BATCH_CHARS:
            raise ReviewError(COMPARISON_PARAGRAPH_TOO_LONG)

        exceeds_limit = batch_size + pair_size > MAX_COMPARISON_BATCH_CHARS
        if exceeds_limit:
            yield batch
            batch = []
            batch_size = 0

        batch.append({"original": original, "anonymized": anonymized})
        batch_size += pair_size

    if batch:
        yield batch


def normalized_contacts(texts: list[str]) -> set[str]:
    """Собирает телефоны и email в едином формате."""
    contacts: set[str] = set()
    for text in texts:
        for match in CONTACT.finditer(text):
            value = match.group()
            is_email = "@" in value
            if is_email:
                contacts.add(value.casefold())
            else:
                digits = "".join(char for char in value if char.isdigit())
                contacts.add("7" + digits[1:])
    return contacts
