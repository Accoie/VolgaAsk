import base64
from io import BytesIO
from unittest.mock import Mock

from docx import Document
from fastapi.testclient import TestClient

from document_generator import api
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
