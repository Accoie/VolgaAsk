import re

from ..instructions.form_replies import SUMMARY_FIELDS_PLACEHOLDER
from template_management.template_models import DocumentTemplate, TemplateField
from . import messages
from .models import DialogAction, DialogDecision, DialogSession, DialogState


MARKDOWN_PUNCTUATION = re.compile(r"[\\\x60*_[\]<>#&~!()+.-]")
BACKTICK_RUN = re.compile(r"`+")


def build_form_reply(
    session: DialogSession,
    template: DocumentTemplate,
    decision: DialogDecision | None,
    missing: list[TemplateField],
    errors: list[str],
) -> str:
    """Формирует вопрос или сводку из проверенных значений."""
    reply = ""
    if decision and not errors and decision.action != DialogAction.GENERATE:
        reply = get_state_reply(decision, session.state)
    if missing:
        reply = build_question_reply(reply, decision.question_key if decision else "", missing)
    else:
        reply = build_summary_reply(reply, template, session)
    return "\n".join([*errors, reply])


def build_question_reply(reply: str, question_key: str, missing: list[TemplateField]) -> str:
    """Формирует вопрос по незаполненным полям в порядке шаблона."""
    first_field = missing[0]
    if not reply or question_key != first_field.key:
        reply = first_field.question or messages.ASK_FIELD.format(caption=inline_code(first_field.caption))
    if len(missing) > 1:
        field_list = "\n".join(f"- {escape_markdown(field.caption)}" for field in missing)
        reply = f"{messages.BULK_FIELDS}\n\n{field_list}\n\n{reply}"
    return reply


def get_state_reply(decision: DialogDecision, state: DialogState) -> str:
    """Разрешает маркер сводки только перед подтверждением генерации."""
    if decision.reply_state != state:
        return ""
    reply = decision.reply.strip()
    if state == DialogState.AWAITING_GENERATION_CONFIRMATION or SUMMARY_FIELDS_PLACEHOLDER not in reply:
        return reply
    if state != DialogState.GENERATED:
        return ""
    reply = reply.replace(f"`{SUMMARY_FIELDS_PLACEHOLDER}`", "")
    return reply.replace(SUMMARY_FIELDS_PLACEHOLDER, "").strip()


def build_summary_reply(reply: str, template: DocumentTemplate, session: DialogSession) -> str:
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


def inline_code(value: str) -> str:
    """Выделяет текст разделителем длиннее любой серии обратных кавычек внутри."""
    longest_run = max(map(len, BACKTICK_RUN.findall(value)), default=0)
    delimiter = "`" * (longest_run + 1)
    if value.startswith("`") or value.endswith("`"):
        value = f" {value} "
    return f"{delimiter}{value}{delimiter}"


def escape_markdown(value: str) -> str:
    """Экранирует символы Markdown в значениях формы."""
    return MARKDOWN_PUNCTUATION.sub(lambda match: "\\" + match[0], value)
