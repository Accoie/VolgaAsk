import pytest
from docx import Document


@pytest.fixture(autouse=True)
def model_environment(monkeypatch):
    monkeypatch.setenv("VOLGATECH_BASE_URL", "https://model.test/api")


@pytest.fixture
def applicant_docx(tmp_path):
    document = Document()
    document.add_paragraph("Заявитель: Петров Пётр")
    path = tmp_path / "source.docx"
    document.save(path)
    return path


@pytest.fixture
def name_replacement():
    return {"items": [{"paragraph_index": 0, "original": "Петров Пётр", "replacement": "Соколов Антон"}]}
