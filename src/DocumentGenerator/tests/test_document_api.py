import base64
from io import BytesIO
from unittest.mock import Mock

from docx import Document
from fastapi.testclient import TestClient

from template_contracts.template_models import DocumentTemplate, TemplateField, FieldType
from template_contracts.catalog import TemplateCandidate
from document_generator import api, DocumentGenerator
from document_generator.form_filling.models import DialogState


def test_generator_exposes_only_the_filling_endpoint():
    assert set(api.app.openapi()["paths"]) == {"/message"}


def test_returns_docx_separately_from_legacy_session(monkeypatch):
    # Arrange
    source = Document()
    source.add_paragraph("Содержимое заявления")
    with BytesIO() as stream:
        source.save(stream)
        content = stream.getvalue()

    def process_message(session, message, **kwargs):
        assert session.state == DialogState.AWAITING_GENERATION_CONFIRMATION
        assert session.values == {"count": 3, "accepted": "да"}
        assert session.changes == [{"accepted": "нет"}]
        session.state = DialogState.GENERATED
        session.message = "Документ готов."
        return "Заявление", content

    monkeypatch.setattr(api, "generator", Mock(process_message=process_message))
    client = TestClient(api.app)

    # Act
    response = client.post("/message", json={
        "session": {
            "state": "REVIEW", "output_path": "old.docx",
            "values": {"count": 3, "accepted": "да"}, "changes": [{"accepted": "нет"}],
        },
        "question": "Подтверждаю",
    })

    # Assert
    assert response.status_code == 200
    result = response.json()
    assert result["state"] == "GENERATED"
    assert "output_path" not in result["session"]
    assert "preview" not in result["file"]
    assert base64.b64decode(result["file"]["content"]) == content


def test_profile_request_is_limited_to_selected_revision(monkeypatch):
    catalog = Mock()
    choice = TemplateCandidate(id="form", title="Справка", revision=2, aliases=[], description="Справка")
    catalog.search.return_value = [choice]
    catalog.get.return_value = DocumentTemplate(
        **choice.published_choice().model_dump(),
        fields=[
            TemplateField(key="student", type=FieldType.STRING, profile_key="full_name"),
            TemplateField(key="purpose", type=FieldType.STRING, question="Для чего нужна справка?"),
        ],
    )
    monkeypatch.setattr("document_generator.document_generator.CatalogClient", lambda: catalog)
    monkeypatch.setattr(api, "generator", DocumentGenerator(Mock()))
    client = TestClient(api.app)

    first = client.post("/message", json={"question": choice.title, "mode": "start"}).json()
    assert first["requestedKeys"] == ["full_name"]
    assert first["session"]["template_id"] == "form__v2"
    assert first["session"]["values"] == {}

    second = client.post("/message", json={
        "session": first["session"], "question": choice.title, "profile": {"full_name": "Иванов Иван"}
    }).json()

    assert second["session"]["values"] == {"student": "Иванов Иван"}
    assert "Для чего нужна справка?" in second["answer"]
    assert "Иванов Иван" not in second["answer"]
    catalog.search.assert_called_once()


def test_stale_actions_cannot_generate_document():
    client = TestClient(api.app)
    for mode in ("confirm", "select"):
        response = client.post("/message", json={"question": "Да", "mode": mode})
        assert response.status_code == 409
