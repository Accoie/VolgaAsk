from dataclasses import dataclass, field
from uuid import uuid4

from template_management.template_models import FieldValue
from .state import DialogState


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
