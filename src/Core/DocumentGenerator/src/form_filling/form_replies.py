import json
import re

from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechError
from pydantic import BaseModel, ConfigDict, ValidationError

from ..instructions.form_replies import FIELD_FEEDBACK, SUMMARY_FIELDS_PLACEHOLDER
from template_contracts.template_models import DocumentTemplate, TemplateField
from .models import DialogAction, DialogDecision, DialogSession, DialogState


MARKDOWN_PUNCTUATION = re.compile(r"[\\\x60*_[\]<>#&~!()+.-]")
BACKTICK_RUN = re.compile(r"`+")


class FieldFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str


class FormReplyWriter:
    def __init__(self, provider: BaseLLMProvider):
        self._provider = provider

    def compose(
        self, session: DialogSession, template: DocumentTemplate,
        decision: DialogDecision | None, errors: list[str], field: TemplateField | None,
    ) -> str:
        """Использует готовую реплику только для подтверждённого шага."""
        if errors:
            return self.request_feedback(field, errors)
        reply = ""
        if decision and decision.action != DialogAction.GENERATE:
            reply = get_state_reply(decision, session.state)
        if field is None:
            return build_summary_reply(reply, template, session)
        if reply and decision and decision.question_key == field.key:
            return reply
        return self.request_feedback(field, [])

    def request_feedback(self, field: TemplateField | None, errors: list[str]) -> str:
        """Запрашивает формулировку без передачи заполненных значений."""
        context: dict[str, object] = {"errors": errors}
        if field:
            context["field"] = {
                "caption": field.caption, "type": field.type.value,
                "hint": field.question, "buttons": bool(field.options),
            }
        try:
            model_response = self._provider.request_json(
                FIELD_FEEDBACK, json.dumps(context, ensure_ascii=False), FieldFeedback.model_json_schema()
            )
            reply = FieldFeedback.model_validate(model_response).reply.strip()
            if reply and SUMMARY_FIELDS_PLACEHOLDER not in reply:
                return reply
        except (VolgatechError, ValidationError):
            pass
        fallback = list(errors)
        if field:
            fallback.append(field.question or inline_code(field.caption))
        return "\n".join(fallback)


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
        reply = SUMMARY_FIELDS_PLACEHOLDER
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
