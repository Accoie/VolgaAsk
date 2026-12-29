from template_contracts.template_models import DocumentTemplate

from ..action_handlers import FieldRestoreHandler, FieldUpdateHandler, cancel_document
from ..fields import list_missing_required_fields
from ..form_replies import FormReplyWriter
from ..models import DialogAction, DialogDecision, DialogSession, DialogState


class FormTransitions:
    def __init__(self, writer: FormReplyWriter):
        self._writer = writer

    def handle_form_action(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> None:
        """Обрабатывает действия, доступные при заполнении и проверке полей."""
        previous_values = session.values.copy()
        errors: list[str] = []
        match decision.action:
            case DialogAction.CANCEL:
                cancel_document(session, decision)
                return
            case DialogAction.UPDATE:
                errors = FieldUpdateHandler.update_fields(session, template, decision, message)
            case DialogAction.RESTORE:
                FieldRestoreHandler.restore_fields(session, template, decision.restore_fields)

        unchanged = previous_values == session.values
        if session.state == DialogState.GENERATED and unchanged:
            self._explain_unchanged_document(session, errors)
            return
        self.advance_form_state(session, template, decision, errors)
        if unchanged:
            session.ready_to_render = False

    def _explain_unchanged_document(self, session: DialogSession, errors: list[str]) -> None:
        """Сохраняет готовый файл без повторной сводки и предложения создать его ещё раз."""
        session.ready_to_render = False
        reasons = errors or ["Нет подтверждённых изменений. Для правки нужны поле и новое значение."]
        session.message = self._writer.request_feedback(None, reasons)

    def advance_form_state(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision | None, errors: list[str]
    ) -> None:
        """Переходит к заполнению обязательных полей или подтверждению сводки."""
        missing = list_missing_required_fields(session, template)
        session.state = DialogState.COLLECTING_DATA if missing else DialogState.AWAITING_GENERATION_CONFIRMATION
        session.ready_to_render = not missing and not errors
        current = missing[0] if missing else None
        session.options = list(current.options) if current else []
        session.message = self._writer.compose(session, template, decision, errors, current)
