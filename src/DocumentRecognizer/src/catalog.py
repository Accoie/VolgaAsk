from template_contracts.catalog import CatalogClient, TemplateUnavailable
from template_contracts.template_models import TemplateField
from .schemas import PublishedTemplate


def published_templates() -> list[PublishedTemplate]:
    """Перечисляет действующие шаблоны для выбора сотрудником."""
    return [PublishedTemplate.model_validate(row) for row in CatalogClient().request("published")]


def load_template(template_id: str, revision: int) -> tuple[str, list[TemplateField]]:
    """Запрашивает поля актуальной редакции."""
    result = CatalogClient().request(f"published/{template_id}/{revision}")
    return result["title"], [TemplateField.model_validate(field) for field in result["fields"]]
