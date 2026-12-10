from template_management.template_models import DocumentTemplate
from ..models import DialogDecision, DialogSession
from .form_transitions import handle_form_action


class CollectingDataHandler:
    def handle_state(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> None:
        """Обрабатывает заполнение и исправление полей формы."""
        handle_form_action(session, template, decision, message)
