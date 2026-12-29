from typing import Annotated

from fastapi import APIRouter, Body, Response

from . import component_service, template_repository, template_service
from .catalog_errors import MissingRecordError
from .template_requests import ArchiveVersion, ComponentInput, TemplateInput

router = APIRouter(prefix="/templates")
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@router.post("/archive/fields")
def list_archived_fields(versions: Annotated[list[ArchiveVersion], Body(min_length=1, max_length=100)]):
    return template_repository.list_archived_fields([(item.template_id, item.revision) for item in versions])


@router.get("")
def list_templates():
    return template_repository.list_forms()


@router.delete("/{key}", status_code=204)
def archive_template(key: str):
    if not template_repository.archive_form(key):
        raise MissingRecordError(template_service.TEMPLATE_NOT_FOUND)
    return Response(status_code=204)


@router.post("/components")
def add_component(component_input: ComponentInput):
    return component_service.add_component(component_input)


@router.put("/components/{key}")
def update_component(key: str, component_input: ComponentInput):
    return component_service.update_component(key, component_input)


@router.delete("/components/{key}", status_code=204)
def remove_component(key: str):
    component_service.remove_component(key)
    return Response(status_code=204)


@router.get("/{key}/editor")
def get_template_editor(key: str):
    return template_service.load_editor(key)


@router.post("/{key}/preview")
def render_template_preview(key: str, changes: TemplateInput):
    return Response(template_service.render_template_preview(key, changes), media_type=DOCX)


@router.post("/{key}/layout")
def render_template_layout(key: str, changes: TemplateInput):
    return Response(template_service.render_template_layout(key, changes), media_type=DOCX)


@router.post("/{key}/publish")
def publish_template(key: str, changes: TemplateInput):
    return template_service.publish_template(key, changes)
