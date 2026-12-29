from datetime import datetime
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from template_management import api, template_repository
from template_management.component_service import build_field_definition
from template_management.template_requests import ComponentInput


@pytest.mark.parametrize("settings", [{}, {"description": "  "}, {"description": None}])
def test_component_can_be_saved_without_description(settings):
    previous = {"key": "reason", "type": "string", "description": "Основание обращения"}
    component = ComponentInput(label="Причина", **settings)

    saved = build_field_definition(Mock(), previous, component)

    assert saved["description"] is None
    assert saved["required"] is True


@pytest.mark.parametrize(
    ("filename", "content", "limit", "expected"),
    [
        ("form.PDF", b"%PDF-1.7", 100, 422),
        ("form.docx", b"%PDF-1.7", 100, 422),
        ("form.txt", b"wrong type", 100, 422),
        ("form.docx", b"broken zip", 100, 422),
        ("form.docx", b"12345", 4, 413),
    ],
)
def test_bad_upload_does_not_create_draft(monkeypatch, filename, content, limit, expected):
    save = Mock()
    monkeypatch.setattr(api.source_service, "MAX_FORM_BYTES", limit)
    monkeypatch.setattr(api.source_service.source_repository, "save_source", save)
    response = TestClient(api.app).post(
        "/templates/upload",
        params={"filename": filename, "title": "Анкета"},
        content=content,
    )

    assert response.status_code == expected
    save.assert_not_called()


def test_version_metadata_does_not_read_docx(monkeypatch):
    factory = MagicMock()
    session = factory.begin.return_value.__enter__.return_value
    session.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "title": "Анкета",
        "file_key": "test",
        "description": "Бланк",
        "aliases": [],
        "protected_fields": [],
    }
    field = {"key": "contact", "type": "string", "profile_key": "phone_number"}
    read_file = Mock()
    monkeypatch.setattr(template_repository, "sessions", lambda: factory)
    monkeypatch.setattr(template_repository, "list_bindings", Mock(return_value=[{"field": field}]))
    monkeypatch.setattr(template_repository, "read_file", read_file)

    response = TestClient(api.app).get("/internal/versions/form__v2/metadata")

    assert response.status_code == 200
    assert response.json()["fields"][0]["profile_key"] == "phone_number"
    assert "content" not in response.json()
    read_file.assert_not_called()


def test_published_titles_exclude_drafts_and_duplicates_before_limiting(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    table = Table(
        template_repository.Form.__tablename__,
        MetaData(),
        Column("title", String),
        Column("revision", Integer),
        Column("deleted_at", DateTime),
    )
    table.create(engine)
    factory = sessionmaker(engine)
    with factory.begin() as session:
        for title, revision, deleted in [
            ("Draft", 0, None),
            ("Archived", 1, datetime.now()),
            (" ", 1, None),
            (" A ", 1, None),
            ("a", 2, None),
            ("B", 2, None),
            ("C", 1, None),
        ]:
            session.execute(table.insert().values(title=title, revision=revision, deleted_at=deleted))
    monkeypatch.setattr(template_repository, "sessions", lambda: factory)

    client = TestClient(api.app)
    assert client.get("/templates/published/titles", params={"limit": 2}).json() == ["A", "B"]
    assert client.get("/templates/published/titles", params={"limit": 0}).status_code == 422
