from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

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

ReviewStatus = Literal["completed", "failed"]


class ReviewCommand(BaseModel):
    allow_external: bool = Field(default=False, strict=True)
    message_id: UUID
    message_type: Literal["review_document"]
    turn_id: Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
    chat_id: UUID
    file_id: UUID

    @field_validator("message_id", "chat_id", "file_id")
    @classmethod
    def require_nonempty_id(cls, value: UUID) -> UUID:
        if not value.int:
            raise ValueError("Идентификатор команды не может быть пустым.")
        return value


class ReviewResult(BaseModel):
    message_id: UUID
    request_id: UUID
    turn_id: int
    chat_id: UUID
    file_id: UUID
    status: ReviewStatus
    report: str


class ReviewError(Exception):
    """Ошибка проверки документа."""


class AnonymizationError(ValueError):
    """Безопасное сообщение об ошибке обезличивания."""
