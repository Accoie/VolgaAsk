from llm.base import BaseLLMProvider
from llm.exceptions import VolgatechError
from llm.volgatech import VolgatechProvider
from template_contracts.catalog import TemplateCatalogClient
from template_contracts.template_models import DocumentTemplate

from .document_rendering.docx_renderer import DocxRenderer
from .errors import DocumentError
from .form_filling.form_message_interpreter import FormMessageInterpreter
from .form_filling.form_replies import document_heading, get_state_reply
from .form_filling.form_state_dispatcher import FormStateDispatcher
from .form_filling.models import DialogDecision, DialogSession, DialogState
from .form_filling.template_selector import TemplateSelector

PREVIOUS_HISTORY_MESSAGES = 6
HISTORY_MESSAGE_MAX_CHARS = 1200


class DocumentGenerator:
    def __init__(self, provider: BaseLLMProvider | None = None):
        """Собирает сервис генерации документов."""
        provider = provider if provider is not None else VolgatechProvider()
        self.template_catalog_client = TemplateCatalogClient()
        self._template_selector = TemplateSelector(self.template_catalog_client, provider)
        self._renderer = DocxRenderer()
        message_interpreter = FormMessageInterpreter(provider)
        self._form_state_dispatcher = FormStateDispatcher(message_interpreter)

    def select_document(self, session: DialogSession, message: str) -> DocumentTemplate | None:
        """Разрешает выбор по сохранённому списку и фиксирует редакцию до загрузки профиля."""
        if session.template_id:
            return self.template_catalog_client.get_template_metadata(session.template_id)
        selection = self._template_selector.select_template(message, session.candidates)
        session.candidates = list(selection.candidates)
        session.options.clear()
        if selection.template_id is None:
            session.message = selection.reply
            return None
        template = self.template_catalog_client.get_template_metadata(selection.template_id)
        session.template_id = template.id
        return template

    def process_message(
        self,
        session: DialogSession,
        message: str,
        *,
        revise: bool = False,
        confirm: bool = False,
        profile: dict[str, str | int] | None = None,
    ) -> tuple[str, bytes] | None:
        """Обрабатывает реплику и возвращает DOCX после успешной генерации."""
        if not self._can_continue_form(session.state, revise=revise):
            return None

        session.ready_to_render = False
        generated_document = None
        try:
            if session.state == DialogState.AWAITING_DOCUMENT:
                self._start_form(session, message, profile or {})
            else:
                generated_document = self._process_selected_form(session, message, confirm)
        except (DocumentError, VolgatechError) as error:
            session.message = str(error)
            return None

        self.record_message_exchange(session, message)
        return generated_document

    @staticmethod
    def _can_continue_form(state: DialogState, *, revise: bool) -> bool:
        """Останавливает отменённый диалог и проверяет режим правки готового документа."""
        if state == DialogState.CANCELLED:
            return False
        return state != DialogState.GENERATED or revise

    def _start_form(self, session: DialogSession, message: str, profile: dict[str, str | int]) -> None:
        """Сразу показывает недостающие поля или сводку выбранного документа."""
        template = self.select_document(session, message)
        if template is None:
            return
        self.start_selected_form(session, template, profile)

    def start_selected_form(
        self, session: DialogSession, template: DocumentTemplate, profile: dict[str, str | int],
    ) -> None:
        session.candidates.clear()
        self._form_state_dispatcher.start_form(session, template, profile)
        session.message = f"{document_heading(template.title)}\n\n{session.message}"

    def _process_selected_form(self, session: DialogSession, message: str, confirm: bool) -> tuple[str, bytes] | None:
        """Применяет решение для выбранной формы и проверяет разрешение на генерацию."""
        template_id = session.require_template_id()
        if confirm and session.state == DialogState.AWAITING_GENERATION_CONFIRMATION:
            template = self.template_catalog_client.get_template(template_id)
        else:
            template = self.template_catalog_client.get_template_metadata(template_id)
        generation_decision = self._form_state_dispatcher.dispatch_state(session, template, message, confirm=confirm)
        if generation_decision is None:
            return None
        return self._generate_document(session, template, generation_decision)

    def render_completed_form(self, session: DialogSession) -> tuple[str, bytes] | None:
        """Создаёт файл только после успешного заполнения или изменения формы."""
        if not session.ready_to_render or session.state != DialogState.AWAITING_GENERATION_CONFIRMATION:
            return None
        session.ready_to_render = False
        try:
            template = self.template_catalog_client.get_template(session.require_template_id())
            return self._generate_document(session, template)
        except DocumentError as error:
            session.message = str(error)
            return None

    def _generate_document(
        self, session: DialogSession, template: DocumentTemplate, generation_decision: DialogDecision | None = None
    ) -> tuple[str, bytes]:
        """Формирует DOCX и завершает диалог после успешного рендеринга."""
        docx_content = self._renderer.render(template, session.values)
        session.state = DialogState.GENERATED
        reply = get_state_reply(generation_decision, session.state) if generation_decision else ""
        session.message = reply or document_heading(template.title)
        return template.title, docx_content

    @staticmethod
    def record_message_exchange(session: DialogSession, user_message: str) -> None:
        """Сохраняет последние реплики активного диалога в пределах лимита."""
        if session.state == DialogState.CANCELLED:
            return
        if session.profile_keys and session.state == DialogState.AWAITING_GENERATION_CONFIRMATION:
            return
        previous_messages = session.recent_messages[-PREVIOUS_HISTORY_MESSAGES:]
        session.recent_messages = [
            *previous_messages,
            user_message[:HISTORY_MESSAGE_MAX_CHARS],
            session.message[:HISTORY_MESSAGE_MAX_CHARS],
        ]
