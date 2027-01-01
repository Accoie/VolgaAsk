import json
import re

from llm.base import BaseLLMProvider
from llm.exceptions import VolgatechError
from pydantic import BaseModel, ConfigDict, ValidationError
from template_contracts.template_models import DocumentTemplate, FieldType, TemplateField

from ..instructions.form_replies import FIELD_FEEDBACK, SUMMARY_FIELDS_PLACEHOLDER
from .models import DialogAction, DialogDecision, DialogSession, DialogState

MARKDOWN_PUNCTUATION = re.compile(r"[\\\x60*_[\]<>#&~!()+.-]")
FIELD_REQUESTS = {
    FieldType.STRING: "Заполните поле «{caption}» в следующем сообщении.",
    FieldType.DATE: "Укажите дату для поля «{caption}» в формате ДД.ММ.ГГГГ.",
    FieldType.INTEGER: "Введите целое число в поле «{caption}».",
    FieldType.CHOICE: "Выберите вариант для поля «{caption}» с помощью кнопок ниже.",
}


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
            return self.request_feedback(field, errors, document_title=template.title)
        reply = ""
        if decision and decision.action != DialogAction.GENERATE:
            reply = get_state_reply(decision, session.state)
        if field is None:
            return build_summary_reply(reply, template, session)
        if decision and decision.question_key == field.key and has_field_instruction(reply, field):
            return reply
        return self.request_feedback(field, [], document_title=template.title)

    def request_feedback(
        self, field: TemplateField | None, errors: list[str], *, document_title: str | None = None,
    ) -> str:
        """Запрашивает формулировку без передачи заполненных значений."""
        context: dict[str, object] = {"errors": errors}
        if document_title:
            context["document"] = document_title
        if field:
            context["field"] = {
                "caption": field.caption, "type": field.type.value,
                "description": field.description, "buttons": bool(field.options),
                "validation_hint": field.validation_hint,
                "constraints": field.constraints.model_dump(include={"min", "max"}, exclude_none=True),
            }
        try:
            model_response = self._provider.request_json(
                FIELD_FEEDBACK, json.dumps(context, ensure_ascii=False), FieldFeedback.model_json_schema()
            )
            reply = FieldFeedback.model_validate(model_response).reply.strip()
            if SUMMARY_FIELDS_PLACEHOLDER not in reply and has_field_instruction(reply, field):
                return reply
        except (VolgatechError, ValidationError):
            pass
        fallback = list(errors)
        if field:
            fallback.append(build_field_request(field, errors))
        return "\n\n".join(fallback)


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


def has_field_instruction(reply: str, field: TemplateField | None) -> bool:
    """Отсекает пустой ответ и название поля без пояснения."""
    if not field:
        return bool(reply)
    text = reply.strip("`*_ «»:.?")
    return bool(text) and text.casefold() != field.caption.strip(":.?").casefold()


def build_field_request(field: TemplateField, errors: list[str]) -> str:
    """Подсказывает, что ввести, даже при недоступности модели."""
    caption = escape_markdown(field.caption)
    description = (field.description or "").strip()
    if field.type == FieldType.STRING and has_field_instruction(description, field):
        request = f"**{caption}**\n{escape_markdown(description)}"
    else:
        request = FIELD_REQUESTS[field.type].format(caption=caption)
        if has_field_instruction(description, field):
            request += "\n" + escape_markdown(description)
    hint = field.validation_hint.strip()
    if hint and hint != description and not any(hint in error for error in errors):
        request += "\n" + escape_markdown(hint)
    return request


def document_heading(title: str) -> str:
    """Выводит название бланка отдельным заголовком."""
    return "### " + escape_markdown(" ".join(title.splitlines()))


def escape_markdown(value: str) -> str:
    """Экранирует символы Markdown в значениях формы."""
    return MARKDOWN_PUNCTUATION.sub(lambda match: "\\" + match[0], value)
