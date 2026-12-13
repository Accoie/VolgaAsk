from dataclasses import dataclass

from llm.base import BaseLLMProvider
from template_management.template_search import TemplateSearch

from ..errors import ProviderError
from ..instructions.template_selection import TEMPLATE_SELECTION_INSTRUCTION
from .context import TemplateSelectionContext


@dataclass(frozen=True)
class TemplateSelection:
    """Выбранная версия и данные из запроса либо вопрос для уточнения."""

    template_id: str | None
    initial_data: str = ""
    reply: str = ""


class TemplateSelector:
    def __init__(self, template_search: TemplateSearch, provider: BaseLLMProvider):
        self.template_search = template_search
        self.provider = provider

    def select_template(self, message: str) -> TemplateSelection:
        """Выбирает опубликованную версию и отделяет просьбу от данных."""
        catalog = [candidate.published_choice() for candidate in self.template_search.search(message)]
        context = TemplateSelectionContext(catalog=catalog, message=message)
        candidate_ids = [template.id for template in catalog]
        response = self.provider.request_json(
            TEMPLATE_SELECTION_INSTRUCTION, context.model_dump_json(), _build_selection_schema(candidate_ids)
        )
        template_id = response.get("template_id")
        if template_id in candidate_ids:
            return TemplateSelection(template_id, initial_data=_initial_data(message, response.get("document_request")))

        reply = response.get("reply")
        if "template_id" in response and template_id is None and isinstance(reply, str) and reply.strip():
            return TemplateSelection(None, reply=reply.strip())
        raise ProviderError("Не удалось выбрать документ. Пожалуйста, уточните, какой документ вам нужен.")


def _initial_data(message: str, request: object) -> str:
    """Передаёт на заполнение только текст вне дословно найденной просьбы."""
    if not isinstance(request, str):
        return ""
    request = request.strip()
    if not request or request not in message:
        return ""
    return message.replace(request, "\n").strip(" \t\r\n,;:")


def _build_selection_schema(candidate_ids: list[str]) -> dict:
    """Ограничивает ответ идентификаторами кандидатов."""
    return {
        "type": "object",
        "properties": {
            "template_id": {"enum": [*candidate_ids, None]},
            "document_request": {"type": "string"},
            "reply": {"type": "string"},
        },
        "required": ["template_id", "document_request", "reply"],
        "additionalProperties": False,
    }
