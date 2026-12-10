from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechError, VolgatechProvider

from .document_rendering.docx_renderer import DocxRenderer
from template_management.template_models import TemplateChoice
from template_management.template_repository import TemplateRepository
from .form_filling.template_selector import TemplateSelector
from .errors import DocumentError
from .form_filling import messages
from .form_filling.form_decision_agent import FormDecisionAgent
from .form_filling.form_replies import reply_for_state
from .form_filling.form_state_dispatcher import FormStateDispatcher
from .form_filling.models import DialogSession, DialogState

PREVIOUS_HISTORY_MESSAGES = 6
HISTORY_MESSAGE_MAX_CHARS = 1200


class DocumentGenerator:
    def __init__(self, provider: BaseLLMProvider | None = None):
        """Собирает сервис генерации документов."""
        provider = provider if provider is not None else VolgatechProvider()
        self.template_repository = TemplateRepository()
        self._template_selector = TemplateSelector(self.template_repository, provider)
        self._renderer = DocxRenderer()
        self._form_state_dispatcher = FormStateDispatcher(FormDecisionAgent(provider))

    def advance(self, session: DialogSession, message: str, *, revise: bool = False,
                suggested: TemplateChoice | None = None) -> tuple[str, bytes] | None:
        """Продолжает сохранённый диалог."""
        if session.state == DialogState.CANCELLED or (session.state == DialogState.GENERATED and not revise):
            return None

        document = None
        try:
            if session.state == DialogState.AWAITING_DOCUMENT:
                self._select_template(session, message, suggested)
            else:
                document = self._advance_selected_template(session, message)
        except (DocumentError, VolgatechError) as error:
            session.message = str(error)
            return None

        if session.state != DialogState.CANCELLED:
            session.recent_messages = [
                *session.recent_messages[-PREVIOUS_HISTORY_MESSAGES:],
                message[:HISTORY_MESSAGE_MAX_CHARS],
                session.message[:HISTORY_MESSAGE_MAX_CHARS],
            ]
        return document

    def _select_template(self, session: DialogSession, message: str, suggested: TemplateChoice | None) -> None:
        """Выбирает шаблон и предлагает подтвердить его."""
        choice, reply = self._template_selector.select_template(message, suggested)
        session.initial_messages = [message] if choice else []
        if choice:
            session.template_id = choice.id
            session.state = DialogState.AWAITING_TEMPLATE_CONFIRMATION
        session.message = reply

    def _advance_selected_template(self, session: DialogSession, message: str) -> tuple[str, bytes] | None:
        """Загружает выбранный шаблон и создаёт DOCX после подтверждения."""
        template = self.template_repository.get(session.template_id)
        generation_decision = self._form_state_dispatcher.dispatch_state(session, template, message)
        if generation_decision is None:
            return None

        document = self._renderer.render(template, session.values)
        session.state = DialogState.GENERATED
        session.message = reply_for_state(generation_decision, session.state) or messages.DOCUMENT_GENERATED
        return template.title, document
