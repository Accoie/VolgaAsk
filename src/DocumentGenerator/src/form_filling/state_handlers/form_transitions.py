from template_management.template_models import DocumentTemplate, TemplateField
from ..action_handlers import RestoreHandler, UpdateHandler, cancel_document
from ..form_replies import build_form_reply
from ..models import DialogAction, DialogDecision, DialogSession, DialogState


def handle_form_action(
    session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
) -> None:
    """Обрабатывает действия, доступные при заполнении и проверке полей."""
    errors: list[str] = []
    match decision.action:
        case DialogAction.CANCEL:
            cancel_document(session, decision)
            return
        case DialogAction.UPDATE:
            errors = UpdateHandler.update_fields(session, template, decision, message)
        case DialogAction.RESTORE:
            RestoreHandler.restore_fields(session, template, decision.restore_fields)

    advance_form_state(session, template, decision, errors)


def advance_form_state(
    session: DialogSession, template: DocumentTemplate, decision: DialogDecision | None, errors: list[str]
) -> None:
    """Переходит к заполнению обязательных полей или подтверждению сводки."""
    missing = missing_required_fields(session, template)
    session.state = DialogState.COLLECTING_DATA if missing else DialogState.AWAITING_GENERATION_CONFIRMATION
    session.message = build_form_reply(session, template, decision, missing, errors)


def missing_required_fields(session: DialogSession, template: DocumentTemplate) -> list[TemplateField]:
    """Находит обязательные поля, для которых ещё нет значения."""
    return [field for field in template.fields if field.required and field.key not in session.values]
