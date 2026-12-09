from ..rendering.renderer import DocumentRenderer
from ..templates.database import DbRegistry
from ..templates.resolver import TemplateResolver
from ..templates.schemas import TemplateChoice
from .agent import DialogAgent
from .handlers import (
    AwaitingDocumentHandler,
    CollectingDataHandler,
    GenerationConfirmationHandler,
    StateHandler,
    TemplateConfirmationHandler,
)
from .session import DialogSession, DialogState


class DialogManager:
    def __init__(
        self, registry: DbRegistry, resolver: TemplateResolver, agent: DialogAgent, renderer: DocumentRenderer
    ):
        generation_confirmation = GenerationConfirmationHandler(registry, agent, renderer)
        self._handlers: dict[DialogState, StateHandler] = {
            DialogState.AWAITING_DOCUMENT: AwaitingDocumentHandler(resolver),
            DialogState.AWAITING_TEMPLATE_CONFIRMATION: TemplateConfirmationHandler(registry, agent),
            DialogState.COLLECTING_DATA: CollectingDataHandler(registry, agent),
            DialogState.AWAITING_GENERATION_CONFIRMATION: generation_confirmation,
            DialogState.GENERATED: generation_confirmation,
        }

    def handle(
        self, session: DialogSession, message: str, suggested: TemplateChoice | None = None, *, revise: bool = False
    ) -> tuple[str, bytes] | None:
        """Передаёт реплику обработчику и обновляет историю диалога."""
        if session.state == DialogState.CANCELLED or (session.state == DialogState.GENERATED and not revise):
            return None

        document = self._handlers[session.state].handle(session, message, suggested)
        if session.state != DialogState.CANCELLED:
            session.recent_messages = [*session.recent_messages[-6:], message[:1200], session.message[:1200]]
        return document
