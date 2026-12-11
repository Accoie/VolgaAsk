from template_management.field_validation import FieldValidator
from template_management.template_models import DocumentTemplate
from .. import messages
from ..action_handlers import UpdateHandler, cancel_document
from ..form_replies import escape_markdown, get_state_reply
from ..models import DialogAction, DialogDecision, DialogSession, DialogState
from .form_transitions import advance_form_state


class TemplateConfirmationHandler:
    def handle_state(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> None:
        """Принимает только подтверждение шаблона, отмену или вопрос о выборе."""
        reply = ""
        match decision.action:
            case DialogAction.CANCEL:
                cancel_document(session, decision)
                return
            case DialogAction.ACCEPT_TEMPLATE:
                errors = self._apply_initial_values(session, template, decision, message)
                advance_form_state(session, template, decision, errors)
                return
            case DialogAction.REPLY:
                reply = get_state_reply(decision, DialogState.AWAITING_TEMPLATE_CONFIRMATION)

        session.message = reply or messages.CONFIRM_TEMPLATE.format(title=escape_markdown(template.title))

    @staticmethod
    def _apply_initial_values(
        session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> list[str]:
        """Заполняет форму значениями из выбора и подтверждения шаблона."""
        source_messages = [message]
        document_request = decision.document_request.strip()
        for initial_message in session.initial_messages:
            if document_request and document_request in initial_message:
                source_messages.extend(initial_message.split(document_request))
        default_values = FieldValidator.resolve_template_defaults(template)
        updates, errors = UpdateHandler.validate_requested_updates(template, default_values, decision, source_messages)
        session.values = {**default_values, **updates}
        session.initial_messages.clear()
        return errors
