"""Внутренний API потребителей опубликованных бланков."""
import base64

from fastapi import APIRouter, Body, HTTPException
from template_contracts.errors import DocumentError

from . import template_repository
from .recognition_layout import load_field_layout
from .template_repository import TemplateRepository
from .template_search import TemplateSearch

router = APIRouter(prefix="/internal")


@router.post("/search")
def search(query: str = Body(embed=True)):
    """Ищет опубликованные бланки в индексе."""
    return TemplateSearch().search(query)


@router.get("/versions/{template_id}/metadata")
def version_metadata(template_id: str):
    """Получает только описание полей для диалога."""
    try:
        return TemplateRepository().get_template(template_id, include_content=False).model_dump()
    except DocumentError as error:
        raise HTTPException(404, str(error)) from error


@router.get("/versions/{template_id}")
def version(template_id: str):
    """Возвращает точную редакцию для начатого диалога."""
    try:
        template = TemplateRepository().get_template(template_id)
        if not template.content:
            raise DocumentError("Файл шаблона недоступен.")
    except DocumentError as error:
        raise HTTPException(404, str(error)) from error
    return template.model_dump() | {"content": base64.b64encode(template.content).decode()}


@router.get("/published")
def published_templates():
    """Перечисляет доступные для распознавания версии."""
    return template_repository.list_published_forms()


@router.get("/published/{template_id}/{revision}")
def load_template(template_id: str, revision: int, include_layout: bool = False):
    form = template_repository.find_published_form(template_id, revision)
    if form is None:
        raise HTTPException(404, "Шаблон изменился или снят с публикации.")
    result = {"title": form.title, "fields": form.fields}
    if include_layout:
        result["layout"] = load_field_layout(form.file_key)
    return result
