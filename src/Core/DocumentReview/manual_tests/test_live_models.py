import os
from io import BytesIO

import pytest
from document_review import DocumentReviewService
from document_review.docx_input.text_extraction import extract_text
from document_review.environment import load_review_environment
from docx import Document
from template_contracts.docx_parts import COMPONENT_LABEL

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DOCUMENT_REVIEW_LIVE") != "1",
    reason="Ручная проверка API на синтетических документах",
)


@pytest.fixture(scope="module", autouse=True)
def configure_live_clients():
    load_review_environment()


@pytest.fixture
def synthetic_application(tmp_path):
    document = Document()
    document.add_paragraph("Заявитель: Озерцов Платон Ильич")
    document.add_paragraph("ИНН: 123456789012")
    document.add_paragraph("Прошу выплатить 150 000 рублей.")
    document.add_paragraph("Основание: справка о социальной помощи № 45126 от 12.11.2026.")
    path = tmp_path / "synthetic_application.docx"
    document.save(path)
    return path


@pytest.mark.asyncio
async def test_qwen_replaces_name_and_preserves_amount(synthetic_application):
    # Arrange
    original = synthetic_application.read_bytes()
    anonymizer = DocumentReviewService().anonymizer

    # Act
    before = extract_text(BytesIO(original))
    after = await anonymizer.anonymize(before)

    # Assert
    assert after[0].startswith("Заявитель: ")
    assert all(part not in after[0] for part in ("Озерцов", "Платон", "Ильич"))
    assert after[1].startswith("ИНН: ") and after[1] != before[1]
    assert after[2] == before[2]
    assert "45126" not in after[3]
    assert after[3].startswith("Основание: справка о социальной помощи № ")
    assert after[3].endswith(" от 12.11.2026.")


@pytest.mark.asyncio
async def test_live_review_returns_gigachat_report(synthetic_application):
    # Arrange
    service = DocumentReviewService()

    # Act
    document = Document(synthetic_application)
    document.add_paragraph().add_run("я нищий")._r[0].set(COMPONENT_LABEL, "Причина обращения")
    document.save(synthetic_application)
    report = await service.review(synthetic_application, allow_external=True)

    # Assert
    assert "Причина обращения" in report
    assert "Озерцов" not in report
    assert "123456789012" not in report
