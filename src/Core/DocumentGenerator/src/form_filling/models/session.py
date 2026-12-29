from dataclasses import dataclass, field
from uuid import uuid4

from template_contracts.template_models import FieldValue, TemplateChoice

from ...errors import DocumentError
from .state import DialogState


@dataclass
class DialogSession:
    ready_to_render: bool = field(default=False, init=False, repr=False)
    id: str = field(default_factory=lambda: uuid4().hex)
    state: DialogState = DialogState.AWAITING_DOCUMENT
    template_id: str | None = None
    values: dict[str, FieldValue] = field(default_factory=dict)
    message: str = ""
    options: list[str] = field(default_factory=list)
    candidates: list[TemplateChoice] = field(default_factory=list)
    profile_keys: list[str] = field(default_factory=list)
    recent_messages: list[str] = field(default_factory=list, repr=False)
    changes: list[dict[str, FieldValue | None]] = field(default_factory=list, repr=False)

    def require_template_id(self) -> str:
        if not self.template_id:
            raise DocumentError("Не выбран шаблон документа.")
        return self.template_id
