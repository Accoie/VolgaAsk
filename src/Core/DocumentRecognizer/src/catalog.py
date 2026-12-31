from pydantic import BaseModel, Field
from template_contracts.catalog import TemplateCatalogClient
from template_contracts.template_models import TemplateField

from .schemas import PublishedTemplate


class RecognitionTemplate(BaseModel):
    title: str
    fields: list[TemplateField]
    layout: list[str] = Field(default_factory=list)


def list_published_templates() -> list[PublishedTemplate]:
    """Перечисляет действующие шаблоны для выбора сотрудником."""
    return [PublishedTemplate.model_validate(row) for row in TemplateCatalogClient().request("published")]


def load_template(template_id: str, revision: int, *, include_layout: bool = False) -> RecognitionTemplate:
    """Запрашивает разметку только при извлечении значений из текста."""
    path = f"published/{template_id}/{revision}"
    if include_layout:
        path += "?include_layout=true"
    return RecognitionTemplate.model_validate(TemplateCatalogClient().request(path))
