from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechError, VolgatechProvider
from template_contracts.template_models import DocumentTemplate
from template_contracts.catalog import CatalogClient

from .document_rendering.docx_renderer import DocxRenderer
from .errors import DocumentError
from .form_filling import messages
from .form_filling.form_message_interpreter import FormMessageInterpreter
from .form_filling.form_replies import get_state_reply, inline_code
from .form_filling.form_state_dispatcher import FormStateDispatcher
from .form_filling.models import DialogDecision, DialogSession, DialogState
from .form_filling.template_selector import TemplateSelector

PREVIOUS_HISTORY_MESSAGES = 6
HISTORY_MESSAGE_MAX_CHARS = 1200


class DocumentGenerator:
    def __init__(self, provider: BaseLLMProvider | None = None):
        """Собирает сервис генерации документов."""
        provider = provider if provider is not None else VolgatechProvider()
        self.template_repository = CatalogClient()
        self._template_selector = TemplateSelector(self.template_repository, provider)
        self._renderer = DocxRenderer()
        message_interpreter = FormMessageInterpreter(provider)
        self._form_state_dispatcher = FormStateDispatcher(message_interpreter)

    def select_document(self, session: DialogSession, message: str) -> DocumentTemplate | None:
        """Разрешает выбор по сохранённому списку и фиксирует редакцию до загрузки профиля."""
        if session.template_id:
            return self.template_repository.get(session.template_id)
        selection = self._template_selector.select_template(message, session.candidates)
        session.candidates = list(selection.candidates)
        session.options = [entry.title for entry in session.candidates]
        if selection.template_id is None:
            session.message = selection.reply
            return None
        template = self.template_repository.get(selection.template_id)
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
        if not self._can_continue_dialog(session.state, revise=revise):
            return None

        generated_document = None
        try:
            if session.state == DialogState.AWAITING_DOCUMENT:
                self._start_form(session, message, profile or {})
            else:
                generated_document = self._process_selected_form(session, message, confirm)
        except (DocumentError, VolgatechError) as error:
            session.message = str(error)
            return None

        self._record_message_exchange(session, message)
        return generated_document

    @staticmethod
    def _can_continue_dialog(state: DialogState, *, revise: bool) -> bool:
        """Останавливает отменённый диалог и проверяет режим правки готового документа."""
        if state == DialogState.CANCELLED:
            return False
        return state != DialogState.GENERATED or revise

    def _start_form(self, session: DialogSession, message: str, profile: dict[str, str | int]) -> None:
        """Сразу показывает недостающие поля или сводку выбранного документа."""
        template = self.select_document(session, message)
        if template is None:
            return
        self._form_state_dispatcher.start_form(session, template, profile)
        session.message = f"Заполняем {inline_code(template.title)}.\n\n{session.message}"

    def _process_selected_form(self, session: DialogSession, message: str, confirm: bool) -> tuple[str, bytes] | None:
        """Применяет решение для выбранной формы и проверяет разрешение на генерацию."""
        template = self.template_repository.get(session.template_id)
        generation_decision = self._form_state_dispatcher.dispatch_state(session, template, message, confirm=confirm)
        if generation_decision is None:
            return None
        return self._generate_document(session, template, generation_decision)

    def _generate_document(
        self, session: DialogSession, template: DocumentTemplate, generation_decision: DialogDecision
    ) -> tuple[str, bytes]:
        """Формирует DOCX и завершает диалог после успешного рендеринга."""
        docx_content = self._renderer.render(template, session.values)
        session.state = DialogState.GENERATED
        session.message = get_state_reply(generation_decision, session.state) or messages.DOCUMENT_GENERATED
        return template.title, docx_content

    @staticmethod
    def _record_message_exchange(session: DialogSession, user_message: str) -> None:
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
