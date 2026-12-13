from llm.volgatech import VolgatechInvalidResponse, VolgatechProvider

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

    async def anonymize(self, paragraphs: list[str]) -> list[str]:
        """Возвращает обезличенные абзацы в исходном порядке."""
        if not any(text.strip() for text in paragraphs):
            raise ValueError("В документе нет доступного текста.")

        document_length = sum(map(len, paragraphs)) + len(paragraphs) - 1
        if document_length > MAX_DOCUMENT_CHARS:
            raise AnonymizationError(f"Текст документа превышает лимит обезличивания ({MAX_DOCUMENT_CHARS} символов).")

        replacements_by_paragraph = await self._request_replacements(paragraphs)
        return [
            replace_text(text, replacements)
            for text, replacements in zip(paragraphs, replacements_by_paragraph, strict=True)
        ]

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
