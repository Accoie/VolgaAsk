from template_contracts.template_models import DocumentTemplate

from ..fields import list_missing_required_fields
from ..models import DialogAction, DialogDecision, DialogSession, DialogState
from .form_transitions import FormTransitions


class GenerationConfirmationHandler:
    def __init__(self, transitions: FormTransitions):
        self._transitions = transitions

    def handle_state(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> DialogDecision | None:
        """Разрешает рендеринг после подтверждения или продолжает редактирование."""
        confirms_generation = (
            decision.action == DialogAction.GENERATE
            and session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
        )
        if confirms_generation and not list_missing_required_fields(session, template):
            return decision

        self._transitions.handle_form_action(session, template, decision, message)
        return None
