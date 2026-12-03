import re
from collections.abc import Iterator
from typing import cast, get_args

from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechError, VolgatechInvalidResponse

from .prompts import ANONYMIZATION_CHECK_PROMPT, CHECK_RETRY
from .schemas import CheckResult, CheckVerdict, ReviewError

MAX_COMPARISON_BATCH_CHARS = 20_000
CONTACT = re.compile(
    r"[\w.+-]+@[\w.-]+\.[A-Za-zА-Яа-я]{2,}"
    r"|(?<![\w+])(?:\+7[ .-]*|8[ .-]+|8(?=\())(?:\(\d{3}\)|\d{3})"
    r"[ .-]*\d{3}[ .-]*\d{2}[ .-]*\d{2}(?!\w)"
)

CHECK_VERDICTS = get_args(CheckVerdict)
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {"verdict": {"enum": list(CHECK_VERDICTS)}},
    "required": ["verdict"],
    "additionalProperties": False,
}


class AnonymizationChecker:
    def __init__(self, model: BaseLLMProvider):
        """Подключает модель повторной проверки."""
        self.model = model

    def check(self, before: list[str], after: list[str]) -> CheckResult:
        """Повторно проверяет готовую копию перед передачей."""
        original_contacts = identifiers(before)
        copy_contacts = identifiers(after)
        has_unchanged_contacts = not original_contacts.isdisjoint(copy_contacts)
        if has_unchanged_contacts:
            return CheckResult(safe=False, verdict="leak")

        for batch in comparison_batches(before, after):
            verdict = self._assess(batch)
            if verdict != "safe":
                return CheckResult(safe=False, verdict=verdict)
            
        return CheckResult(safe=True, verdict="safe")

    def _assess(self, batch: list[dict[str, str]]) -> CheckVerdict:
        """Повторяет запрос, если модель не вернула допустимый вердикт."""
        prompts = (ANONYMIZATION_CHECK_PROMPT, ANONYMIZATION_CHECK_PROMPT + CHECK_RETRY)
        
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
        raise ReviewError("Не удалось сопоставить текст для повторной проверки.")

    batch: list[dict[str, str]] = []
    batch_size = 0
    for original, anonymized in zip(before, after, strict=True):
        pair_size = len(original) + len(anonymized)
        if not pair_size:
            continue
        if pair_size > MAX_COMPARISON_BATCH_CHARS:
            raise ReviewError("Абзац слишком длинный для повторной проверки.")

        exceeds_limit = batch_size + pair_size > MAX_COMPARISON_BATCH_CHARS
        if exceeds_limit:
            yield batch
            batch = []
            batch_size = 0

        batch.append({"original": original, "anonymized": anonymized})
        batch_size += pair_size

    if batch:
        yield batch


def identifiers(texts: list[str]) -> set[str]:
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
