from unittest.mock import Mock

from fastapi.testclient import TestClient

from template_management import api
from template_management.template_models import TemplateChoice


def test_published_catalog_uses_shared_repository(monkeypatch):
    template = TemplateChoice(id="leave", title="Отпуск", description="Заявление", aliases=["отпуск"])
    list_templates = Mock(return_value=[template])
    monkeypatch.setattr(api.TemplateRepository, "list_templates", list_templates)
    initialize_catalog = Mock()
    monkeypatch.setattr(api, "initialize_catalog", initialize_catalog)

    with TestClient(api.app) as client:
        response = client.get("/templates/published")

    initialize_catalog.assert_called_once_with()
    list_templates.assert_called_once_with()
    assert response.status_code == 200
    assert response.json() == [template.model_dump()]


def test_template_management_exposes_full_template_lifecycle():
    paths = api.app.openapi()["paths"]
    expected_methods = {
        "/templates": "get",
        "/templates/published": "get",
        "/templates/catalog": "get",
        "/templates/catalog/{source}/import": "post",
        "/templates/upload": "post",
        "/templates/{key}/source": "get",
        "/templates/{key}/editor": "get",
        "/templates/{key}/layout": "post",
        "/templates/{key}/preview": "post",
        "/templates/{key}/publish": "post",
        "/templates/{key}": "delete",
        "/templates/components": "post",
    }

    for path, method in expected_methods.items():
        assert method in paths[path]
    assert {"put", "delete"} <= paths["/templates/components/{key}"].keys()
