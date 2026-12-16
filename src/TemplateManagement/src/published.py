"""Внутренний API потребителей опубликованных бланков."""
import base64

from fastapi import APIRouter, HTTPException, Body
from sqlalchemy import select
from template_contracts.errors import DocumentError
from .models import Form, sessions
from .template_repository import TemplateRepository, bindings
from .template_search import TemplateSearch

router = APIRouter(prefix="/internal")


@router.post("/search")
def search(query: str = Body(embed=True)):
    """Ищет опубликованные бланки в индексе."""
    return TemplateSearch().search(query)


@router.get("/versions/{template_id}")
def version(template_id: str):
    """Возвращает точную редакцию для начатого диалога."""
    try:
        template = TemplateRepository().get(template_id)
    except DocumentError as error:
        raise HTTPException(404, str(error)) from error
    return template.model_dump() | {"content": base64.b64encode(template.content).decode()}


@router.get("/published")
def published_templates():
    """Перечисляет доступные для распознавания версии."""
    query = select(Form.id, Form.revision, Form.title).where(
        Form.deleted_at.is_(None), Form.revision > 0
    ).order_by(Form.title, Form.id)
    with sessions()() as db:
        return db.execute(query).mappings().all()


@router.get("/published/{template_id}/{revision}")
def load_template(template_id: str, revision: int):
    """Проверяет актуальность редакции перед извлечением и сохранением."""
    with sessions().begin() as db:
        title = db.scalar(select(Form.title).where(
            Form.id == template_id, Form.revision == revision, Form.deleted_at.is_(None), Form.revision > 0
        ))
        if title is None:
            raise HTTPException(404, "Шаблон изменился или снят с публикации.")
        return {"title": title, "fields": [row["field"] for row in bindings(db, template_id, revision)]}
