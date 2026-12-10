from typing import Protocol

from template_management.template_models import DocumentTemplate
from ..models import DialogDecision, DialogSession


class StateHandler(Protocol):
    def handle_state(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> DialogDecision | None:
        """Применяет решение и возвращает его, если генерация разрешена."""
        ...
