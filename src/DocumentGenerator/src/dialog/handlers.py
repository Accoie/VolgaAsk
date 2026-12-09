from typing import Protocol

from ..rendering.renderer import DocumentRenderer
from ..templates.database import DbRegistry
from ..templates.resolver import TemplateResolver
from ..templates.schemas import DocumentTemplate, TemplateChoice, TemplateField
from . import messages
from .agent import DialogAgent
from .presentation import reply_for_state, show_form_step
from .schemas import DialogAction, DialogDecision
from .session import DialogSession, DialogState
from .updates import apply_field_updates, apply_initial_values, restore_fields


class StateHandler(Protocol):
    def handle(
        self, session: DialogSession, message: str, suggested: TemplateChoice | None
    ) -> tuple[str, bytes] | None:
        """Обрабатывает реплику на текущем этапе и возвращает готовый документ."""
        ...


class AwaitingDocumentHandler:
    def __init__(self, resolver: TemplateResolver):
        self.resolver = resolver

    def handle(self, session: DialogSession, message: str, suggested: TemplateChoice | None) -> None:
        """Выбирает шаблон и предлагает подтвердить его."""
        choice, reply = self.resolver.select_template(message, suggested)
        session.initial_messages = [message] if choice else []
        if choice:
            session.template_id = choice.id
            session.state = DialogState.AWAITING_TEMPLATE_CONFIRMATION
        session.message = reply


class TemplateConfirmationHandler:
    def __init__(self, registry: DbRegistry, agent: DialogAgent):
        self.registry = registry
        self.agent = agent

    def handle(self, session: DialogSession, message: str, suggested: TemplateChoice | None) -> None:
        """Принимает только подтверждение шаблона, отмену или вопрос о выборе."""
        template = self.registry.get(session.template_id)
        decision = self.agent.decide(template, session, message)
        match decision.action:
            case DialogAction.CANCEL:
                cancel_document(session, decision)
            case DialogAction.ACCEPT_TEMPLATE:
                errors = apply_initial_values(session, template, decision, message)
                advance_form(session, template, decision, errors)
            case _:
                reply = reply_for_state(decision, session.state) if decision.action == DialogAction.REPLY else ""
                session.message = reply or messages.CONFIRM_TEMPLATE.format(title=template.title)


class CollectingDataHandler:
    def __init__(self, registry: DbRegistry, agent: DialogAgent):
        self.registry = registry
        self.agent = agent

    def handle(self, session: DialogSession, message: str, suggested: TemplateChoice | None) -> None:
        """Обрабатывает заполнение и исправление полей формы."""
        template = self.registry.get(session.template_id)
        decision = self.agent.decide(template, session, message)
        handle_form_action(session, template, decision, message)


class GenerationConfirmationHandler:
    def __init__(self, registry: DbRegistry, agent: DialogAgent, renderer: DocumentRenderer):
        self.registry = registry
        self.agent = agent
        self.renderer = renderer

    def handle(
        self, session: DialogSession, message: str, suggested: TemplateChoice | None
    ) -> tuple[str, bytes] | None:
        """Создаёт подтверждённый DOCX или продолжает редактирование формы."""
        template = self.registry.get(session.template_id)
        decision = self.agent.decide(template, session, message)
        if (
            decision.action == DialogAction.GENERATE
            and session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
            and not missing_required_fields(session, template)
        ):
            document = self.renderer.render(template, session.values)
            session.state = DialogState.GENERATED
            session.message = reply_for_state(decision, session.state) or messages.DOCUMENT_GENERATED
            return template.title, document

        handle_form_action(session, template, decision, message)
        return None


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
            errors = apply_field_updates(session, template, decision, message)
        case DialogAction.RESTORE:
            restore_fields(session, template, decision.restore_fields)

    advance_form(session, template, decision, errors)


def cancel_document(session: DialogSession, decision: DialogDecision) -> None:
    """Завершает оформление и очищает черновик."""
    session.state = DialogState.CANCELLED
    session.template_id = None
    session.values.clear()
    session.initial_messages.clear()
    session.recent_messages.clear()
    session.changes.clear()
    session.message = reply_for_state(decision, session.state) or messages.DOCUMENT_CANCELLED


def advance_form(
    session: DialogSession, template: DocumentTemplate, decision: DialogDecision, errors: list[str]
) -> None:
    """Переходит к заполнению обязательных полей или подтверждению сводки."""
    missing = missing_required_fields(session, template)
    session.state = DialogState.COLLECTING_DATA if missing else DialogState.AWAITING_GENERATION_CONFIRMATION
    show_form_step(session, template, decision, missing, errors)


def missing_required_fields(session: DialogSession, template: DocumentTemplate) -> list[TemplateField]:
    """Находит обязательные поля, для которых ещё нет значения."""
    return [field for field in template.fields if field.required and field.key not in session.values]
