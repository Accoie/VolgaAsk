from pydantic import BaseModel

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

class ReviewRequest(BaseModel):
    """Разрешение на внешний анализ документа."""

    allow_external: bool = False


class ReviewError(Exception):
    """Ошибка проверки документа."""


class AnonymizationError(ValueError):
    """Безопасное сообщение об ошибке обезличивания."""
