from .. import messages
from ..form_replies import reply_for_state
from ..models import DialogDecision, DialogSession, DialogState


def cancel_document(session: DialogSession, decision: DialogDecision) -> None:
    """Завершает оформление и очищает черновик."""
    session.state = DialogState.CANCELLED
    session.template_id = None
    session.values.clear()
    session.initial_messages.clear()
    session.recent_messages.clear()
    session.changes.clear()
    session.message = reply_for_state(decision, session.state) or messages.DOCUMENT_CANCELLED
