from ..form_replies import get_state_reply
from ..models import DialogDecision, DialogSession, DialogState


def cancel_document(session: DialogSession, decision: DialogDecision) -> None:
    """Завершает оформление и очищает черновик."""
    session.state = DialogState.CANCELLED
    session.template_id = None
    session.values.clear()
    session.options.clear()
    session.profile_keys.clear()
    session.recent_messages.clear()
    session.changes.clear()
    session.message = (
        get_state_reply(decision, session.state) or "Не удалось получить ответ модели при отмене оформления."
    )
