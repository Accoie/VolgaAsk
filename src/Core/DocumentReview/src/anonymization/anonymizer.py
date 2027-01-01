import re
from collections.abc import Iterator

from llm.exceptions import VolgatechInvalidResponseError
from llm.volgatech import VolgatechProvider

from ..docx_input.text_extraction import ReviewText
from ..instructions.personal_data import PERSONAL_DATA_INSTRUCTION, REPLACEMENT_RETRY_INSTRUCTION
from ..schemas import REPLACEMENTS_RESPONSE_SCHEMA, AnonymizationError
from .replacements import replace_text, validate_replacements

WORD = re.compile(r"[^\W\d_]+")
NUMERIC_SEQUENCE = re.compile(r"\d+(?:[\s()+./-]+\d+)*")
DIGIT_GROUP = re.compile(r"\d+")
MIN_NAME_PART_LENGTH = 2
MAX_DOCUMENT_CHARS = 10_000
MAX_REPLACEMENT_ATTEMPTS = 2


class DocumentAnonymizer:
    """Обезличивает текст для проверки."""

    def __init__(self, model: VolgatechProvider):
        """Подключает модель для подбора замен."""
        self.model = model

    async def anonymize_for_review(self, document: ReviewText) -> list[str]:
        paragraphs, originals = await self._replace_personal_data(document.paragraphs)
        protected = document.component_values | originals
        if not protected or contains_original_values(paragraphs, protected, originals):
            raise AnonymizationError("Не удалось подтвердить обезличивание. Внешняя проверка отменена.")
        return paragraphs

    async def anonymize(self, paragraphs: list[str]) -> list[str]:
        sanitized, _ = await self._replace_personal_data(paragraphs)
        return sanitized

    async def _replace_personal_data(self, paragraphs: list[str]) -> tuple[list[str], set[str]]:
        """Возвращает обезличенные абзацы в исходном порядке."""
        if not any(text.strip() for text in paragraphs):
            raise ValueError("В документе нет доступного текста.")

        document_length = sum(map(len, paragraphs)) + len(paragraphs) - 1
        if document_length > MAX_DOCUMENT_CHARS:
            raise AnonymizationError(f"Текст документа превышает лимит обезличивания ({MAX_DOCUMENT_CHARS} символов).")

        replacements_by_paragraph = await self._request_replacements(paragraphs)
        sanitized = [
            replace_text(text, replacements)
            for text, replacements in zip(paragraphs, replacements_by_paragraph, strict=True)
        ]
        originals = {quote for replacements in replacements_by_paragraph for quote in replacements}
        return sanitized, originals

    async def _request_replacements(self, paragraphs: list[str]) -> list[dict[str, str]]:
        """Запрашивает и проверяет замены для всех абзацев документа."""
        numbered_paragraphs = [{"paragraph_index": index, "text": text} for index, text in enumerate(paragraphs)]
        prompt = PERSONAL_DATA_INSTRUCTION
        for _ in range(MAX_REPLACEMENT_ATTEMPTS):
            try:
                response = await self.model.request_json_async(
                    prompt, numbered_paragraphs, REPLACEMENTS_RESPONSE_SCHEMA
                )
            except VolgatechInvalidResponseError:
                reason = "Ответ должен быть объектом JSON."
            else:
                try:
                    return validate_replacements(response.get("items"), paragraphs)
                except AnonymizationError:
                    raise
                except ValueError as error:
                    reason = str(error)
            prompt = PERSONAL_DATA_INSTRUCTION + REPLACEMENT_RETRY_INSTRUCTION.format(reason=reason)
        raise AnonymizationError("Модель дважды предложила некорректный набор замен.")


def contains_original_values(paragraphs: list[str], originals: set[str], personal_data: set[str]) -> bool:
    """Сравнивает слова целиком, не склеивая цифры из разных реквизитов."""
    text = " ".join(" ".join(paragraphs).casefold().split())
    words = set(WORD.findall(text))
    protected_numbers = {decimal_digits(value) for value in originals if not any(char.isalpha() for char in value)}
    if contains_protected_number(paragraphs, protected_numbers - {""}):
        return True
    for original in originals:
        value = " ".join(original.casefold().split())
        if not any(char.isalpha() for char in value):
            continue
        if re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", text):
            return True
        if has_repeated_name_part(original, words, identified=original in personal_data):
            return True
    return False


def contains_protected_number(paragraphs: list[str], protected: set[str]) -> bool:
    """Сравнивает реквизиты с целыми группами цифр, в том числе внутри составного номера."""
    if not protected:
        return False
    lengths = {len(value) for value in protected}
    for line in paragraphs:
        for sequence in NUMERIC_SEQUENCE.finditer(line):
            if any(value in protected for value in number_fragments(sequence.group(), lengths)):
                return True
    return False


def number_fragments(sequence: str, lengths: set[int]) -> Iterator[str]:
    """Границы групп не позволяют найти, например, курс 2 внутри числа 12."""
    digits = decimal_digits(sequence)
    boundaries = {0}
    end = 0
    for group in DIGIT_GROUP.finditer(sequence):
        end += len(group[0])
        for length in lengths:
            start = end - length
            if start in boundaries:
                yield digits[start:end]
        boundaries.add(end)


def decimal_digits(text: str) -> str:
    return "".join(char for char in text if char.isdecimal())


def has_repeated_name_part(original: str, words: set[str], *, identified: bool) -> bool:
    """Проверяет подписи и частичные замены ФИО, в том числе с инициалами."""
    parts = WORD.findall(original)
    if len(parts) < 2:
        return False
    if not identified and not all(part[0].isupper() for part in parts):
        return False
    return any(len(part) >= MIN_NAME_PART_LENGTH and part.casefold() in words for part in parts)
