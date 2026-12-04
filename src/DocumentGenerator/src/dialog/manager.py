from collections.abc import Sequence

from ..errors import ProviderError
from ..rendering.renderer import DocumentRenderer
from ..rendering.validator import FieldValidator, display_value
from ..templates.database import DbRegistry
from ..templates.resolver import TemplateResolver
from ..templates.schemas import DocumentTemplate, TemplateChoice
from . import messages
from .agent import DialogAgent
from .schemas import DialogDecision
from .session import DialogSession, DialogState
from .updates import validated_updates


class DialogManager:
    def __init__(self, registry: DbRegistry, resolver: TemplateResolver, agent: DialogAgent, renderer: DocumentRenderer):
        self.registry = registry
        self.resolver = resolver
        self.agent = agent
        self.renderer = renderer

    def handle(self, session: DialogSession, message: str, suggested: TemplateChoice | None = None,
               *, revise: bool = False) -> None:
        """Продолжает диалог или открывает сформированный документ для правки."""
        if session.state == DialogState.IDLE:
            self._resolve(session, message, suggested)
        elif session.state == DialogState.CANCELLED or (session.state == DialogState.GENERATED and not revise):
            return
        else:
            template = self.registry.get(session.template_id)
            decision = self.agent.decide(template, session, message)
            self._execute(session, template, decision, message)

        if session.state != DialogState.CANCELLED:
            session.recent_messages = [*session.recent_messages[-6:], message[:1200], session.message[:1200]]

    def _resolve(self, session: DialogSession, message: str, suggested: TemplateChoice | None) -> None:
        """Предлагает один бланк для подтверждения."""
        choice = suggested or self.resolver.resolve(message)
        if choice is None:
            session.initial_messages.clear()
            session.message = messages.TEMPLATE_NOT_FOUND
            return
        session.initial_messages = [message]
        session.template_id = choice.id
        session.state = DialogState.TEMPLATE_SUGGESTED
        session.message = messages.TEMPLATE_FOUND.format(title=choice.title)

    def _execute(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> None:
        """Допускает только действия, подходящие текущему этапу."""
        if decision.action == "cancel":
            self._cancel(session)
            return

        if session.state == DialogState.TEMPLATE_SUGGESTED:
            self._handle_offer(session, template, decision, message)
            return

        match decision.action:
            case "generate":
                self._generate(session, template, decision)
            case "update":
                self._update(session, template, decision, message)
            case "restore":
                restore(session, template, decision.restore_fields)
                self._prompt(session, template, decision)
            case "reply":
                self._prompt(session, template, decision, [decision.reply])
            case _:
                self._prompt(session, template, decision)

    @staticmethod
    def _cancel(session: DialogSession) -> None:
        """Завершает оформление и очищает черновик."""
        session.state = DialogState.CANCELLED
        session.template_id = session.output_path = None
        session.values.clear()
        session.initial_messages.clear()
        session.recent_messages.clear()
        session.changes.clear()
        session.message = messages.DOCUMENT_CANCELLED

    def _handle_offer(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> None:
        """Начинает заполнение после согласия или повторяет предложение."""
        if decision.action == "accept_template":
            self._accept(session, template, decision, message)
            return
        hint = decision.reply if decision.action == "reply" else ""
        question = messages.CONFIRM_TEMPLATE.format(title=template.title)
        session.message = "\n".join(filter(None, (hint, question)))

    def _accept(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> None:
        """Принимает явно указанные данные вместе с подтверждением шаблона."""
        sources = [message]
        request = decision.document_request.strip()
        for initial in session.initial_messages:
            if request and request in initial:
                sources.extend(initial.split(request))
        defaults = FieldValidator.defaults(template)
        updates, errors = validated_updates(template, defaults, decision, sources)
        session.values = {**defaults, **updates}
        session.initial_messages.clear()
        self._prompt(session, template, decision, errors)

    def _generate(self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision) -> None:
        """Создаёт DOCX после подтверждения актуальной сводки."""
        summary_confirmed = (
            session.state == DialogState.REVIEW and session.message.endswith(summary(session, template))
        )
        required_fields_filled = all(field.key in session.values for field in template.fields if field.required)
        if not (summary_confirmed and required_fields_filled):
            self._prompt(session, template, decision)
            return

        session.output_path = self.renderer.render(template, session.values)
        session.state = DialogState.GENERATED
        session.message = messages.DOCUMENT_CREATED.format(path=session.output_path)

    def _update(
        self, session: DialogSession, template: DocumentTemplate, decision: DialogDecision, message: str
    ) -> None:
        """Записывает проверенные значения и сохраняет прежние для отмены правок."""
        updates, errors = validated_updates(template, session.values, decision, [message])
        previous_values = {
            key: session.values.get(key)
            for key, value in updates.items()
            if value != session.values.get(key)
        }
        if previous_values:
            session.changes = [*session.changes[-19:], previous_values]
        session.values.update(updates)
        self._prompt(session, template, decision, errors)

    @staticmethod
    def _prompt(
        session: DialogSession, template: DocumentTemplate, decision: DialogDecision, notices: Sequence[str] = ()
    ) -> None:
        """Показывает незаполненные поля или актуальную сводку."""
        missing = [field for field in template.fields if field.required and field.key not in session.values]
        if missing:
            session.state = DialogState.COLLECTING_DATA
            field = missing[0]
            suggested_question = decision.question if decision.question_key == field.key else ""
            question = field.question or suggested_question.strip() or messages.ASK_FIELD.format(caption=field.caption)
            prompt = messages.MISSING_FIELDS.format(
                captions=", ".join(field.caption for field in missing), question=question
            )
        else:
            session.state = DialogState.REVIEW
            prompt = summary(session, template)
        session.message = "\n".join(filter(None, [*notices, prompt]))


def restore(session: DialogSession, template: DocumentTemplate, keys: list[str]) -> None:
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


def summary(session: DialogSession, template: DocumentTemplate) -> str:
    """Показывает значения всех полей перед созданием DOCX."""
    lines = [messages.SUMMARY_HEADER.format(title=template.title)]
    for field in template.fields:
        value = session.values.get(field.key)
        shown = display_value(value) if value is not None else messages.EMPTY_FIELD
        label = field.caption.replace("\\", "\\\\").replace("*", "\\*")
        text = shown.replace("\\", "\\\\").replace("*", "\\*")
        lines.append(f"**{label}**: {text}")
    lines.append(messages.CONFIRM_SUMMARY)
    return "\n".join(lines)
