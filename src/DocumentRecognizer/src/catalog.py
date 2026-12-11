from sqlalchemy import select

from template_management.template_repository import bindings
from template_management.template_models import TemplateField
from template_management.models import Form, sessions

from .schemas import PublishedTemplate

PUBLISHED_TEMPLATE_UNAVAILABLE = "Шаблон изменился или снят с публикации. Загрузите фотографию ещё раз."


class TemplateUnavailable(ValueError):
    """Выбранная редакция больше не опубликована."""


def published_templates() -> list[PublishedTemplate]:
    """Возвращает только действующие опубликованные редакции."""
    query = select(Form.id, Form.revision, Form.title).where(
        Form.deleted_at.is_(None), Form.revision > 0
    ).order_by(Form.title, Form.id)
    with sessions()() as db:
        return [PublishedTemplate.model_validate(row) for row in db.execute(query).mappings()]


def load_template(template_id: str, revision: int) -> tuple[str, list[TemplateField]]:
    """Читает название и компоненты выбранной опубликованной редакции."""
    with sessions().begin() as db:
        title = db.scalar(select(Form.title).where(
            Form.id == template_id, Form.revision == revision, Form.deleted_at.is_(None), Form.revision > 0
        ))
        if title is None:
            raise TemplateUnavailable(PUBLISHED_TEMPLATE_UNAVAILABLE)
        fields = [TemplateField.model_validate(item["field"]) for item in bindings(db, template_id, revision)]
        return title, fields
