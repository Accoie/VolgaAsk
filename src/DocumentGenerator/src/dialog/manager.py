from ..errors import ProviderError
from ..prompts.dialog import SUMMARY_FIELDS_PLACEHOLDER
from ..rendering.renderer import DocumentRenderer
from ..rendering.validator import FieldValidator
from ..templates.database import DbRegistry
from ..templates.resolver import TemplateResolver
from ..templates.schemas import DocumentTemplate, TemplateChoice
from . import messages
from .agent import DialogAgent
from .schemas import DialogAction, DialogDecision
from .session import DialogSession, DialogState
from .updates import validated_updates


class DialogManager:
    def __init__(self, registry: DbRegistry, resolver: TemplateResolver, agent: DialogAgent, renderer: DocumentRenderer):
        self.registry = registry
        self.resolver = resolver
        self.agent = agent
        self.renderer = renderer

    def handle(self, session: DialogSession, message: str, suggested: TemplateChoice | None = None,
               *, revise: bool = False) -> tuple[str, bytes] | None:
        """Применяет решение модели и обновляет историю диалога."""
        if session.state == DialogState.CANCELLED or (session.state == DialogState.GENERATED and not revise):
            return None

        document = None
        if session.state == DialogState.AWAITING_DOCUMENT:
            self._select_document_template(session, message, suggested)
        else:
            template = self.registry.get(session.template_id)
            decision = self.agent.decide(template, session, message)
            document = self._apply_decision(session, template, decision, message)

        if session.state != DialogState.CANCELLED:
            session.recent_messages = [*session.recent_messages[-6:], message[:1200], session.message[:1200]]
        return document

    def _select_document_template(
        self, session: DialogSession, message: str, suggested: TemplateChoice | None
    ) -> None:
        """Выбирает бланк и готовит следующий вопрос."""
        choice, reply = self.resolver.select_template(message, suggested)
        session.initial_messages = [message] if choice else []
        if choice:
            session.template_id = choice.id
            session.state = DialogState.AWAITING_TEMPLATE_CONFIRMATION
        session.message = reply

    def _apply_decision(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> tuple[str, bytes] | None:
        """Исполняет допустимое действие и определяет следующий этап."""
        if decision.action == DialogAction.CANCEL:
            self._cancel(session)
            session.message = decision.reply.strip() if decision.reply_state == session.state else ""
            session.message = session.message or messages.DOCUMENT_CANCELLED
            return None

        errors = []
        if session.state == DialogState.AWAITING_TEMPLATE_CONFIRMATION:
            if decision.action != DialogAction.ACCEPT_TEMPLATE:
                reply = ""
                if decision.action == DialogAction.REPLY and decision.reply_state == session.state:
                    reply = decision.reply.strip()
                session.message = reply or messages.CONFIRM_TEMPLATE.format(title=template.title)
                return None
            errors = self._accept_template(session, template, decision, message)
        else:
            match decision.action:
                case DialogAction.GENERATE if self._can_generate(session, template):
                    document = self.renderer.render(template, session.values)
                    session.state = DialogState.GENERATED
                    reply = decision.reply.strip() if decision.reply_state == session.state else ""
                    session.message = reply or messages.DOCUMENT_GENERATED
                    return template.title, document
                case DialogAction.UPDATE:
                    errors = self._update_fields(session, template, decision, message)
                case DialogAction.RESTORE:
                    restore_fields(session, template, decision.restore_fields)
        self._continue_dialog(session, template, decision, errors)
        return None

    @staticmethod
    def _cancel(session: DialogSession) -> None:
        """Завершает оформление и очищает черновик."""
        session.state = DialogState.CANCELLED
        session.template_id = None
        session.values.clear()
        session.initial_messages.clear()
        session.recent_messages.clear()
        session.changes.clear()

    @staticmethod
    def _accept_template(
        session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> list[str]:
        """Принимает данные, указанные при выборе и подтверждении шаблона."""
        sources = [message]
        request = decision.document_request.strip()
        for initial in session.initial_messages:
            if request and request in initial:
                sources.extend(initial.split(request))
        default_values = FieldValidator.resolve_template_defaults(template)
        updates, errors = validated_updates(template, default_values, decision, sources)
        session.values = {**default_values, **updates}
        session.initial_messages.clear()
        return errors

    @staticmethod
    def _can_generate(session: DialogSession, template: DocumentTemplate) -> bool:
        """Требует подтверждения сводки и заполненности обязательных полей."""
        return session.state == DialogState.AWAITING_GENERATION_CONFIRMATION and all(
            field.key in session.values for field in template.fields if field.required
        )

    @staticmethod
    def _update_fields(
        session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> list[str]:
        """Записывает проверенные значения и сохраняет историю правок."""
        updates, errors = validated_updates(template, session.values, decision, [message])
        previous_values = {
            key: session.values.get(key)
            for key, value in updates.items()
            if value != session.values.get(key)
        }
        if previous_values:
            session.changes = [*session.changes[-19:], previous_values]
        session.values.update(updates)
        return errors

    @staticmethod
    def _continue_dialog(
        session: DialogSession, template: DocumentTemplate, decision: DialogDecision, errors: list[str]
    ) -> None:
        """Показывает вопрос или формирует сводку из проверенных значений."""
        missing = [field for field in template.fields if field.required and field.key not in session.values]
        session.state = DialogState.COLLECTING_DATA if missing else DialogState.AWAITING_GENERATION_CONFIRMATION
        reply = decision.reply.strip()
        if errors or decision.reply_state != session.state or decision.action == DialogAction.GENERATE:
            reply = ""
        if missing:
            first_field = missing[0]
            if not reply or decision.question_key != first_field.key or SUMMARY_FIELDS_PLACEHOLDER in reply:
                reply = first_field.question or messages.ASK_FIELD.format(caption=first_field.caption)
            if len(missing) > 1:
                field_list = "\n".join(f"- {escape_markdown(field.caption)}" for field in missing)
                reply = f"{messages.BULK_FIELDS}\n\n{field_list}\n\n{reply}"
        else:
            reply = render_summary(reply, template, session)
        session.message = "\n".join([*errors, reply])


def render_summary(reply: str, template: DocumentTemplate, session: DialogSession) -> str:
    """Подставляет в сводку фактически сохранённые значения."""
    if reply.count(SUMMARY_FIELDS_PLACEHOLDER) != 1:
        reply = messages.CONFIRM_SUMMARY
    lines = []
    for field in template.fields:
        value = session.values.get(field.key)
        caption = escape_markdown(field.caption)
        text = escape_markdown(str(value)) if value is not None else "—"
        lines.append(f"**{caption}**: {text}")
    return reply.replace(SUMMARY_FIELDS_PLACEHOLDER, "\n".join(lines))


def escape_markdown(value: str) -> str:
    """Экранирует символы Markdown в значениях формы."""
    return value.replace("\\", "\\\\").replace("*", "\\*")


def restore_fields(session: DialogSession, template: DocumentTemplate, keys: list[str]) -> None:
    """Отменяет последний шаг или последнее изменение каждого названного поля."""
    if set(keys) - {field.key for field in template.fields}:
        raise ProviderError(messages.UNKNOWN_RESTORE_FIELD)
    if not session.changes:
        return
    for key in keys or list(session.changes[-1]):
        for change in reversed(session.changes):
            if key in change:
                previous = change.pop(key)
                if previous is None:
                    session.values.pop(key, None)
                else:
                    session.values[key] = previous
                break
    session.changes = [change for change in session.changes if change]
