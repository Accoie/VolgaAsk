from ..prompts.form_filling import SUMMARY_FIELDS_PLACEHOLDER
from template_management.template_models import DocumentTemplate, TemplateField
from . import messages
from .models import DialogAction, DialogDecision, DialogSession, DialogState


def show_form_step(
    session: DialogSession,
    template: DocumentTemplate,
    decision: DialogDecision,
    missing: list[TemplateField],
    errors: list[str],
) -> None:
    """Показывает вопрос или формирует сводку из проверенных значений."""
    reply = reply_for_state(decision, session.state)
    if errors or decision.action == DialogAction.GENERATE:
        reply = ""
    if missing:
        reply = render_field_question(reply, decision.question_key, missing)
    else:
        reply = render_summary(reply, template, session)
    session.message = "\n".join([*errors, reply])


def render_field_question(reply: str, question_key: str, missing: list[TemplateField]) -> str:
    """Показывает незаполненные поля в порядке шаблона."""
    first_field = missing[0]
    if not reply or question_key != first_field.key or SUMMARY_FIELDS_PLACEHOLDER in reply:
        reply = first_field.question or messages.ASK_FIELD.format(caption=first_field.caption)
    if len(missing) > 1:
        field_list = "\n".join(f"- {escape_markdown(field.caption)}" for field in missing)
        reply = f"{messages.BULK_FIELDS}\n\n{field_list}\n\n{reply}"
    return reply


def reply_for_state(decision: DialogDecision, state: DialogState) -> str:
    """Возвращает реплику модели для фактического состояния диалога."""
    return decision.reply.strip() if decision.reply_state == state else ""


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
