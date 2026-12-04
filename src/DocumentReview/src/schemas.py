from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, StrictBool

REPLACEMENT_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "paragraph_index": {"type": "integer"},
        "original": {"type": "string"},
        "replacement": {"type": "string"},
    },
    "required": ["paragraph_index", "original", "replacement"],
    "additionalProperties": False,
}

REPLACEMENTS_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": REPLACEMENT_ITEM_SCHEMA}},
    "required": ["items"],
    "additionalProperties": False,
}

CheckVerdict = Literal["safe", "leak", "content_changed", "uncertain"]
CHECK_VERDICTS = get_args(CheckVerdict)
VERDICT_SCHEMA = {
    "type": "object",
    "properties": {"verdict": {"type": "string", "enum": list(CHECK_VERDICTS)}},
    "required": ["verdict"],
    "additionalProperties": False,
}

CHECK_MESSAGES = {
    "safe": "Проверка обезличивания пройдена.",
    "leak": "В обезличенной копии остались исходные персональные данные.",
    "content_changed": "По оценке модели, при обезличивании изменилось содержание документа.",
    "uncertain": "Модель Волгатеха не смогла уверенно подтвердить обезличивание.",
}


class ReviewRequest(BaseModel):
    """Разрешение на внешний анализ документа."""

    allow_external: bool = False


class CheckResult(BaseModel):
    """Вердикт проверки обезличенной копии."""

    model_config = ConfigDict(extra="forbid")
    safe: StrictBool
    verdict: CheckVerdict

    @property
    def message(self) -> str:
        """Возвращает сообщение о решении проверки."""
        return CHECK_MESSAGES[self.verdict]


class ReviewError(Exception):
    """Ошибка проверки документа."""


class AnonymizationError(ValueError):
    """Безопасное сообщение об ошибке обезличивания."""
