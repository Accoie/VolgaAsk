import re

from ..errors import FieldError, ProviderError
from ..rendering.renderer import DocumentRenderer
from ..rendering.validator import FieldValidator, display_value
from ..templates.database import DbRegistry
from ..templates.resolver import TemplateResolver
from ..templates.schemas import DocumentTemplate, TemplateChoice
from .agent import DialogAgent
from .schemas import DialogDecision
from .session import DialogSession, DialogState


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

    def _resolve(self, session, message, suggested):
        """Предлагает один бланк для подтверждения."""
        choice = suggested or self.resolver.resolve(message)
        if choice is None:
            session.initial_messages.clear()
            session.message = "Подходящий шаблон не найден. Опиши, какое заявление нужно."
            return
        session.initial_messages = [message]
        session.template_id = choice.id
        session.state = DialogState.TEMPLATE_SUGGESTED
        session.message = f"Я нашёл документ «{choice.title}». Заполнить его?"

    def _execute(self, session, template, decision, message):
        """Допускает только действия, подходящие текущему этапу."""
        if decision.action == "cancel":
            session.state = DialogState.CANCELLED
            session.template_id = session.output_path = None
            session.values.clear()
            session.initial_messages.clear()
            session.recent_messages.clear()
            session.changes.clear()
            session.message = "Создание документа отменено. Можешь задать обычный вопрос."
            return

        if session.state == DialogState.TEMPLATE_SUGGESTED:
            if decision.action == "accept_template":
                self._accept(session, template, decision, message)
            else:
                hint = decision.reply if decision.action == "reply" else ""
                session.message = (hint + "\n" if hint else "") + f"Заполнить документ «{template.title}»?"
            return

        match decision.action:
            case "generate" if session.state == DialogState.REVIEW and session.message.endswith(summary(session, template)):
                if all(field.key in session.values for field in template.fields if field.required):
                    session.output_path = self.renderer.render(template, session.values)
                    session.state = DialogState.GENERATED
                    session.message = f"Документ создан: {session.output_path}"
                    return
            case "update":
                updates, errors = validated_updates(template, session.values, decision, [message])
                changes = {key: session.values.get(key) for key in updates if updates[key] != session.values.get(key)}
                if changes:
                    session.changes = [*session.changes[-19:], changes]
                session.values.update(updates)
                self._prompt(session, template, decision, errors)
                return
            case "restore":
                restore(session, template, decision.restore_fields)
            case "reply":
                self._prompt(session, template, decision, [decision.reply])
                return
        self._prompt(session, template, decision)

    def _accept(self, session, template, decision, message):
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

    @staticmethod
    def _prompt(session, template, decision, notices=()):
        """Показывает незаполненные поля или актуальную сводку."""
        missing = [field for field in template.fields if field.required and field.key not in session.values]
        if missing:
            session.state = DialogState.COLLECTING_DATA
            field = missing[0]
            suggested_question = decision.question if decision.question_key == field.key else ""
            question = field.question or suggested_question.strip() or f"Укажи значение поля «{field.caption}»."
            prompt = "Осталось указать: " + ", ".join(field.caption for field in missing) + ".\n" + question
        else:
            session.state = DialogState.REVIEW
            prompt = summary(session, template)
        session.message = "\n".join(filter(None, [*notices, prompt]))


def validated_updates(template: DocumentTemplate, values: dict, decision: DialogDecision, sources: list[str]):
    """Проверяет происхождение значений до применения изменений."""
    fields = {field.key: field for field in template.fields}
    proposals = dict(decision.updates)
    for edit in decision.replacements:
        previous = values.get(edit.key)
        if not isinstance(previous, str) or not edit.old or not quoted(edit.new, sources):
            raise ProviderError("Не удалось проверить предложенную замену.")
        matches = list(re.finditer(r"(?<!\w)" + re.escape(edit.old) + r"(?!\w)", previous))
        if len(matches) != 1:
            raise ProviderError("Не удалось однозначно определить заменяемую часть поля.")
        start, end = matches[0].span()
        proposals[edit.key] = previous[:start] + edit.new + previous[end:]

    if proposals.keys() - fields.keys() or any(not quoted(value, sources) for value in decision.updates.values()):
        raise ProviderError("Модель предложила поле или значение, которое не удалось подтвердить.")
    updates, errors = {}, []
    for key, value in proposals.items():
        try:
            updates[key] = FieldValidator.validate(fields[key], value)
        except FieldError as error:
            errors.append(f"«{fields[key].caption}». {error}")
    return updates, errors


def quoted(value: str, sources: list[str]) -> bool:
    """Проверяет наличие отдельного фрагмента в реплике пользователя."""
    pattern = r"(?<!\w)" + re.escape(value) + r"(?!\w)"
    return bool(value.strip()) and any(re.search(pattern, source) for source in sources)


def restore(session, template, keys):
    """Отменяет последний шаг или последнее изменение каждого названного поля."""
    if set(keys) - {field.key for field in template.fields}:
        raise ProviderError("Модель предложила восстановить неизвестное поле.")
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


def summary(session, template):
    """Показывает значения всех полей перед созданием DOCX."""
    lines = [f"Проверь данные для документа «{template.title}»."]
    for field in template.fields:
        value = session.values.get(field.key)
        shown = display_value(value) if value is not None else "не указано"
        label = field.caption.replace("\\", "\\\\").replace("*", "\\*")
        text = shown.replace("\\", "\\\\").replace("*", "\\*")
        lines.append(f"**{label}**: {text}")
    lines.append("Подтверди создание DOCX или укажи, что нужно исправить.")
    return "\n".join(lines)
