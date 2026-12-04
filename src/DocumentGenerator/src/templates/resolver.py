import json
import logging
import re

from snowballstemmer import stemmer

from ..errors import ProviderError
from llm.base import BaseLLMProvider
from .schemas import TemplateChoice

logger = logging.getLogger(__name__)


class TemplateResolver:
    def __init__(self, registry, provider: BaseLLMProvider):
        """Подготавливает поиск по реестру."""
        self.registry = registry
        self.provider = provider

    def resolve(self, message: str) -> TemplateChoice | None:
        """Выбирает один подходящий шаблон для запроса."""
        templates = self.registry.list_templates()
        if not templates or not message.strip():
            return None
        matches = self.match(message, templates)
        if len(matches) == 1:
            return matches[0]
        return self._ask_model(message, matches or templates)

    @staticmethod
    def match(message: str, templates: list[TemplateChoice]) -> list[TemplateChoice]:
        """Сопоставляет название и синонимы из опубликованного каталога."""
        stem = stemmer("russian")
        query = TemplateResolver._phrase(stem, message)
        if not query.strip():
            return []
        matches = []
        for template in templates:
            phrases = [template.title, *template.aliases, template.description]
            normalized = [TemplateResolver._phrase(stem, phrase) for phrase in phrases]
            if any(phrase.strip() and phrase in query for phrase in normalized):
                matches.append(template)
        return matches

    @staticmethod
    def _phrase(stem, text: str) -> str:
        """Нормализует словоформы для поиска фразы."""
        words = re.findall(r"\w+", text.casefold().replace("ё", "е"))
        return " " + " ".join(stem.stemWords(words)) + " "

    def _ask_model(self, message: str, templates: list[TemplateChoice]) -> TemplateChoice | None:
        """Просит модель выбрать один документ из переданного каталога."""
        catalog = [item.model_dump(include={"id", "title", "description", "aliases"}) for item in templates]
        by_id = {item.id: item for item in templates}
        schema = {
            "type": "object",
            "properties": {"template_id": {"enum": [*by_id, None]}},
            "required": ["template_id"],
            "additionalProperties": False,
        }
        instruction = (
            "Выбери один наиболее подходящий документ из каталога по смыслу запроса. "
            "Верни его идентификатор в template_id. Если подходящего документа нет, верни null. Каталог: "
            + json.dumps(catalog, ensure_ascii=False)
        )
        result = self.provider.request_json(instruction, message, schema)
        template_id = result.get("template_id")
        if template_id is None and "template_id" in result:
            return None
        if isinstance(template_id, str) and template_id in by_id:
            return by_id[template_id]
        logger.warning("Ответ модели содержит некорректный идентификатор шаблона")
        raise ProviderError("Модель не смогла выбрать документ. Уточни запрос.")
