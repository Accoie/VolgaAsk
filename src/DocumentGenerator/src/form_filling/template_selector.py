import logging

from llm.base import BaseLLMProvider
from template_management.template_models import TemplateChoice
from template_management.template_search import TemplateSearch

from ..errors import ProviderError
from ..instructions.template_selection import TEMPLATE_SELECTION_INSTRUCTION
from .context import TemplateSelectionContext

TEMPLATE_SELECTION_FAILED = "Не удалось выбрать документ. Пожалуйста, уточните, какой документ вам нужен."

logger = logging.getLogger(__name__)


class TemplateSelector:
    def __init__(self, template_search: TemplateSearch, provider: BaseLLMProvider):
        self.template_search = template_search
        self.provider = provider

    def select_template(
        self, message: str, suggested: TemplateChoice | None = None
    ) -> tuple[TemplateChoice | None, str]:
        """За один запрос получает выбранный шаблон и реплику."""
        candidate_templates = [candidate.published_choice() for candidate in self.template_search.search(message)]
        if suggested is not None:
            candidate_templates.sort(key=lambda candidate: candidate.id != suggested.id)

        context = TemplateSelectionContext(catalog=candidate_templates, message=message)
        candidates_by_id = {template.id: template for template in candidate_templates}
        response_schema = _build_selection_schema(list(candidates_by_id))

        model_response = self.provider.request_json(
            TEMPLATE_SELECTION_INSTRUCTION, context.model_dump_json(), response_schema
        )
        return _validate_selection_response(model_response, candidates_by_id)


def _build_selection_schema(candidate_ids: list[str]) -> dict:
    """Ограничивает ответ идентификаторами кандидатов."""
    return {
        "type": "object",
        "properties": {
            "template_id": {"enum": [*candidate_ids, None]},
            "reply": {"type": "string", "minLength": 1},
        },
        "required": ["template_id", "reply"],
        "additionalProperties": False,
    }


def _validate_selection_response(
    model_response: dict, candidates_by_id: dict[str, TemplateChoice]
) -> tuple[TemplateChoice | None, str]:
    """Проверяет выбор по каталогу и наличие реплики для пользователя."""
    template_id = model_response.get("template_id")
    reply = model_response.get("reply")
    selected_template = candidates_by_id.get(template_id) if isinstance(template_id, str) else None
    reported_no_match = "template_id" in model_response and template_id is None
    template_selection_is_valid = selected_template is not None or reported_no_match
    reply_text = reply.strip() if isinstance(reply, str) else ""
    if template_selection_is_valid and reply_text:
        return selected_template, reply_text

    logger.warning("Ответ модели содержит некорректный идентификатор шаблона")
    raise ProviderError(TEMPLATE_SELECTION_FAILED)
