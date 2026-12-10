import json
import logging
import re

from llm.base import BaseLLMProvider
from snowballstemmer import stemmer
from template_management.template_models import TemplateChoice
from template_management.template_repository import TemplateRepository

from ..errors import ProviderError
from ..instructions.template_selection import TEMPLATE_SELECTION_INSTRUCTION

logger = logging.getLogger(__name__)
SEARCH_WORD = re.compile(r"\w+")


class TemplateSelector:
    def __init__(self, template_repository: TemplateRepository, provider: BaseLLMProvider):
        """Подготавливает поиск по реестру."""
        self.template_repository = template_repository
        self.provider = provider

    def select_template(
        self, message: str, suggested: TemplateChoice | None = None
    ) -> tuple[TemplateChoice | None, str]:
        """За один запрос получает выбранный шаблон и реплику."""
        templates = [suggested] if suggested else self.template_repository.list_templates()
        matches = self.match(message, templates) if not suggested else templates
        candidate_templates = matches or templates
        if not message.strip() and not suggested:
            candidate_templates = []
        return self._ask_model(message, candidate_templates, fixed=len(matches) == 1)

    @staticmethod
    def match(message: str, templates: list[TemplateChoice]) -> list[TemplateChoice]:
        """Сопоставляет название и синонимы из опубликованного каталога."""
        stem = stemmer("russian")
        query = TemplateSelector._phrase(stem, message)
        if not query.strip():
            return []
        matches = []
        for template in templates:
            phrases = [template.title, *template.aliases, template.description]
            normalized = [TemplateSelector._phrase(stem, phrase) for phrase in phrases]
            if any(phrase.strip() and phrase in query for phrase in normalized):
                matches.append(template)
        return matches

    @staticmethod
    def _phrase(stem, text: str) -> str:
        """Нормализует словоформы для поиска фразы."""
        words = SEARCH_WORD.findall(text.casefold().replace("ё", "е"))
        return " " + " ".join(stem.stemWords(words)) + " "

    def _ask_model(
        self, message: str, templates: list[TemplateChoice], *, fixed: bool
    ) -> tuple[TemplateChoice | None, str]:
        """Просит модель выбрать один документ из переданного каталога."""
        catalog = [item.model_dump(include={"id", "title", "description", "aliases"}) for item in templates]
        by_id = {item.id: item for item in templates}
        allowed_ids = list(by_id) if fixed else [*by_id, None]
        schema = {
            "type": "object",
            "properties": {"template_id": {"enum": allowed_ids}, "reply": {"type": "string", "minLength": 1}},
            "required": ["template_id", "reply"],
            "additionalProperties": False,
        }
        context = json.dumps({"catalog": catalog, "message": message, "fixed": fixed}, ensure_ascii=False)
        result = self.provider.request_json(TEMPLATE_SELECTION_INSTRUCTION, context, schema)
        template_id = result.get("template_id")
        reply = result.get("reply")
        selected_template = by_id.get(template_id) if isinstance(template_id, str) else None
        can_report_no_match = not fixed and template_id is None and "template_id" in result
        template_selection_is_valid = selected_template is not None or can_report_no_match
        reply_text = reply.strip() if isinstance(reply, str) else ""
        if template_selection_is_valid and reply_text:
            return selected_template, reply_text
        logger.warning("Ответ модели содержит некорректный идентификатор шаблона")
        raise ProviderError("Модель не смогла выбрать документ. Уточни запрос.")
