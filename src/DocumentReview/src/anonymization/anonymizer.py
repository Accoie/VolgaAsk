from llm.volgatech import VolgatechInvalidResponse, VolgatechProvider

from ..docx_input.text_extraction import ReviewText
from ..instructions.personal_data import PERSONAL_DATA_INSTRUCTION, REPLACEMENT_RETRY_INSTRUCTION
from ..schemas import AnonymizationError, REPLACEMENTS_RESPONSE_SCHEMA
from .replacements import replace_text, validate_replacements


MAX_DOCUMENT_CHARS = 10_000
MAX_REPLACEMENT_ATTEMPTS = 2


class Anonymizer:
    """Обезличивает текст для проверки."""

    def __init__(self, model: VolgatechProvider):
        """Подключает модель для подбора замен."""
        self.model = model

    async def anonymize_for_review(self, document: ReviewText) -> list[str]:
        paragraphs, originals = await self._replace_personal_data(document.paragraphs)
        protected = document.component_values | originals
        if not protected or contains_originals(paragraphs, protected):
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
                response = await self.model.request_json_async(prompt, numbered_paragraphs, REPLACEMENTS_RESPONSE_SCHEMA)
            except VolgatechInvalidResponse:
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


def contains_originals(paragraphs: list[str], originals: set[str]) -> bool:
    """Проверяет и повторы, пропущенные при замене в другом абзаце."""
    text = " ".join(" ".join(paragraphs).casefold().split())
    digits = "".join(char for char in text if char.isdecimal())
    for original in originals:
        value = " ".join(original.casefold().split())
        if not value:
            continue
        if value in text:
            return True
        if not any(char.isalpha() for char in value):
            number = "".join(char for char in value if char.isdecimal())
            if number and number in digits:
                return True
    return False
