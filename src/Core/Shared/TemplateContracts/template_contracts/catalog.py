import base64
import os

import httpx
from pydantic import BaseModel

from .errors import DocumentError
from .template_models import DocumentTemplate, TemplateChoice

CATALOG_TIMEOUT_SECONDS = 120


class TemplateCandidate(BaseModel):
    id: str
    revision: int
    title: str
    description: str
    aliases: list[str]

    def published_choice(self) -> TemplateChoice:
        """Представляет найденную редакцию в формате диалогового каталога."""
        template_id = self.id
        if self.revision != 1:
            template_id = f"{template_id}__v{self.revision}"
        return TemplateChoice(id=template_id, title=self.title, description=self.description, aliases=self.aliases)


class TemplateCatalogClient:
    """Читает опубликованные версии только через внутренний API каталога."""

    def search(self, query: str) -> list[TemplateCandidate]:
        """Запрашивает ранжированные версии шаблонов."""
        return [TemplateCandidate.model_validate(row) for row in self.request("search", query)]

    def get_template_metadata(self, template_id: str) -> DocumentTemplate:
        return DocumentTemplate.model_validate(self.request(f"versions/{template_id}/metadata"))

    def get_template(self, template_id: str) -> DocumentTemplate:
        """Получает выбранную редакцию с исходным бланком."""
        result = self.request(f"versions/{template_id}")
        return DocumentTemplate.model_validate({**result, "content": base64.b64decode(result["content"])})

    def request(self, path: str, query: str | None = None):
        """Отличает снятую публикацию от недоступности каталога."""
        url = os.environ.get("TEMPLATE_URL", "http://template-management:8000") + "/internal/" + path
        try:
            with httpx.Client(timeout=CATALOG_TIMEOUT_SECONDS) as client:
                response = client.get(url) if query is None else client.post(url, json={"query": query})
            if response.status_code == 404:
                raise TemplateUnavailable("Шаблон изменился или снят с публикации.")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as error:
            raise DocumentError("Каталог шаблонов временно недоступен.") from error


class TemplateUnavailable(DocumentError):
    """Запрошенная версия отсутствует в каталоге."""
