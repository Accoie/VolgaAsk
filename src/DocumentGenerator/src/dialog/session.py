from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4

from ..templates.schemas import FieldValue


class DialogState(StrEnum):
    AWAITING_DOCUMENT = "AWAITING_DOCUMENT"
    AWAITING_TEMPLATE_CONFIRMATION = "AWAITING_TEMPLATE_CONFIRMATION"
    COLLECTING_DATA = "COLLECTING_DATA"
    AWAITING_GENERATION_CONFIRMATION = "AWAITING_GENERATION_CONFIRMATION"
    GENERATED = "GENERATED"
    CANCELLED = "CANCELLED"

    @classmethod
    def _missing_(cls, value):
        """Принимает состояния ранее сохранённых черновиков."""
        if not isinstance(value, str):
            return None
        return {
            "IDLE": cls.AWAITING_DOCUMENT,
            "TEMPLATE_SUGGESTED": cls.AWAITING_TEMPLATE_CONFIRMATION,
            "REVIEW": cls.AWAITING_GENERATION_CONFIRMATION,
        }.get(value)


@dataclass
class DialogSession:
    id: str = field(default_factory=lambda: uuid4().hex)
    state: DialogState = DialogState.AWAITING_DOCUMENT
    template_id: str | None = None
    values: dict[str, FieldValue] = field(default_factory=dict)
    message: str = ""
    initial_messages: list[str] = field(default_factory=list, repr=False)
    recent_messages: list[str] = field(default_factory=list, repr=False)
    changes: list[dict[str, FieldValue | None]] = field(default_factory=list, repr=False)
