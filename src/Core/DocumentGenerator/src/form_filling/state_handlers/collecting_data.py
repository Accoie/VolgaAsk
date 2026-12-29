from template_contracts.template_models import DocumentTemplate

from ..models import DialogDecision, DialogSession
from .form_transitions import FormTransitions


class FieldCollectionHandler:
    def __init__(self, transitions: FormTransitions):
        self._transitions = transitions

    def handle_state(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> None:
        """Обрабатывает заполнение и исправление полей формы."""
        self._transitions.handle_form_action(session, template, decision, message)
