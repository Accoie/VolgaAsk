from template_contracts.template_models import DocumentTemplate
from ..models import DialogAction, DialogDecision, DialogSession, DialogState
from .form_transitions import handle_form_action
from ..fields import missing_required_fields


class GenerationConfirmationHandler:
    def handle_state(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> DialogDecision | None:
        """Разрешает рендеринг после подтверждения или продолжает редактирование."""
        confirms_generation = (
            decision.action == DialogAction.GENERATE
            and session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
        )
        if confirms_generation and not missing_required_fields(session, template):
            return decision

        handle_form_action(session, template, decision, message)
        return None
