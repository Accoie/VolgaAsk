import json
import logging
import re

from snowballstemmer import stemmer

from ..errors import ProviderError
from ..llm.base import BaseLLMProvider
from .schemas import TemplateChoice

logger = logging.getLogger(__name__)


class TemplateResolver:
    def __init__(self, registry, provider: BaseLLMProvider):
        """Подготавливает поиск по реестру."""
        self.registry = registry
        self.provider = provider

    def resolve(self, message: str) -> list[TemplateChoice]:
        """Ищет подходящие шаблоны для запроса."""
        templates = self.registry.list_templates()
        if not templates or not message.strip():
            return []
        return self.match(message, templates) or self._ask_model(message, templates)

    @staticmethod
    def match(message: str, templates: list[TemplateChoice], *, exact: bool = False) -> list[TemplateChoice]:
        """Сопоставляет название и синонимы из опубликованного каталога."""
        stem = stemmer("russian")
        query = TemplateResolver._phrase(stem, message)
        if not query.strip():
            return []
        matches = []
        for template in templates:
            phrases = [template.title, *template.aliases]
            if not exact:
                phrases.append(template.description)
            candidates = [TemplateResolver._phrase(stem, phrase) for phrase in phrases]
            if any(query == phrase if exact else phrase.strip() and phrase in query for phrase in candidates):
                matches.append(template)
        return matches

    @staticmethod
    def _phrase(stem, text: str) -> str:
        """Нормализует словоформы для поиска фразы."""
        words = re.findall(r"\w+", text.casefold().replace("ё", "е"))
        return " " + " ".join(stem.stemWords(words)) + " "

    def _ask_model(self, message: str, templates: list[TemplateChoice]) -> list[TemplateChoice]:
        """Уточняет выбор среди известных документов."""
        catalog = [item.model_dump(include={"id", "title", "description", "aliases"}) for item in templates]
        ids = [item.id for item in templates]
        schema = {
            "type": "object",
            "properties": {"ids": {"type": "array", "items": {"enum": ids}}},
            "required": ["ids"],
            "additionalProperties": False,
        }
        instruction = (
            "Подбери документы для запроса. Верни объект с массивом ids. "
            "Если запрос неоднозначен, перечисли подходящие варианты. "
            "Если совпадений нет, верни пустой массив. Каталог: "
            + json.dumps(catalog, ensure_ascii=False)
        )
        result = self.provider.request_json(instruction, message, schema).get("ids")
        if not isinstance(result, list) or any(item not in ids for item in result):
            logger.warning("Ответ модели содержит некорректный список шаблонов")
            raise ProviderError("Модель не смогла выбрать документ. Уточни запрос.")
        return [item for item in templates if item.id in result]
