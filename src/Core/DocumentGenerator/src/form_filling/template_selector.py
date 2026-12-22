from dataclasses import dataclass

from llm.base import BaseLLMProvider
from template_contracts.catalog import TemplateCatalogClient
from template_contracts.template_models import TemplateChoice

from ..errors import ProviderError
from ..instructions.template_selection import TEMPLATE_SELECTION_INSTRUCTION
from .context import TemplateSelectionContext


@dataclass(frozen=True)
class TemplateSelection:
    """Выбранная версия либо вопрос для уточнения."""

    template_id: str | None
    reply: str = ""
    candidates: tuple[TemplateChoice, ...] = ()


class TemplateSelector:
    def __init__(self, template_search: TemplateCatalogClient, provider: BaseLLMProvider):
        self.template_search = template_search
        self.provider = provider

    def select_template(self, message: str, previous: list[TemplateChoice] | None = None) -> TemplateSelection:
        """Выбирает опубликованную версию."""
        catalog = previous or [candidate.published_choice() for candidate in self.template_search.search(message)]
        exact = [entry for entry in catalog if entry.title.casefold() == message.strip().casefold()]
        if len(exact) == 1:
            return TemplateSelection(exact[0].id)

        context = TemplateSelectionContext(catalog=catalog, message=message)
        candidate_ids = [template.id for template in catalog]
        response = self.provider.request_json(
            TEMPLATE_SELECTION_INSTRUCTION, context.model_dump_json(), _build_selection_schema(candidate_ids)
        )
        template_id = response.get("template_id")
        if template_id in candidate_ids:
            return TemplateSelection(template_id)

        reply = response.get("reply")
        if "template_id" in response and template_id is None and isinstance(reply, str) and reply.strip():
            proposed = response.get("candidates", [])
            choices = tuple(entry for entry in catalog if isinstance(proposed, list) and entry.id in proposed)
            return TemplateSelection(None, reply.strip(), choices if len(choices) > 1 else ())
        raise ProviderError("Не удалось выбрать документ. Пожалуйста, уточните, какой документ вам нужен.")


def _build_selection_schema(candidate_ids: list[str]) -> dict:
    """Ограничивает ответ идентификаторами кандидатов."""
    candidates = {"type": "array", "items": {"type": "string"}}
    if candidate_ids:
        candidates["items"]["enum"] = candidate_ids
    return {
        "type": "object",
        "properties": {
            "template_id": {"enum": [*candidate_ids, None]},
            "reply": {"type": "string"},
            "candidates": candidates,
        },
        "required": ["template_id", "reply", "candidates"],
        "additionalProperties": False,
    }
