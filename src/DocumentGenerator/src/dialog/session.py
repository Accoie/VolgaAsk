from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from uuid import uuid4

from ..templates.schemas import FieldValue
from .messages import ASK_DOCUMENT


class DialogState(StrEnum):
    IDLE = "IDLE"
    TEMPLATE_SUGGESTED = "TEMPLATE_SUGGESTED"
    COLLECTING_DATA = "COLLECTING_DATA"
    REVIEW = "REVIEW"
    GENERATED = "GENERATED"
    CANCELLED = "CANCELLED"


@dataclass
class DialogSession:
    id: str = field(default_factory=lambda: uuid4().hex)
    state: DialogState = DialogState.IDLE
    template_id: str | None = None
    values: dict[str, FieldValue] = field(default_factory=dict)
    message: str = ASK_DOCUMENT
    output_path: Path | None = None
    initial_messages: list[str] = field(default_factory=list, repr=False)
    recent_messages: list[str] = field(default_factory=list, repr=False)
    changes: list[dict[str, FieldValue | None]] = field(default_factory=list, repr=False)
