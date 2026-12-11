import os
from io import BytesIO

import pytest
from docx import Document

from document_review import DocumentReviewService
from document_review.anonymization.anonymization_checker import AnonymizationChecker
from document_review.anonymization.anonymizer import Anonymizer
from document_review.docx_input.text_extraction import extract_text
from llm.volgatech import VolgatechProvider

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DOCUMENT_REVIEW_LIVE") != "1",
    reason="Ручная проверка API на синтетических документах",
)


@pytest.fixture
def synthetic_application(tmp_path):
    document = Document()
    document.add_paragraph("Заявитель: Озерцов Платон Ильич")
    document.add_paragraph("ИНН: 123456789012")
    document.add_paragraph("Прошу выплатить 150 000 рублей.")
    path = tmp_path / "synthetic_application.docx"
    document.save(path)
    return path


def test_deepseek_replaces_name_and_preserves_amount(synthetic_application):
    # Arrange
    original = synthetic_application.read_bytes()
    model = VolgatechProvider.for_documents(think=False, structured_output=True)
    anonymizer = Anonymizer(model)

    # Act
    before = extract_text(BytesIO(original)).paragraphs
    after = anonymizer.anonymize(before)
    result = AnonymizationChecker(model).check(before, after)

    # Assert
    assert after[0].startswith("Заявитель: ")
    assert all(part not in after[0] for part in ("Озерцов", "Платон", "Ильич"))
    assert after[1].startswith("ИНН: ") and after[1] != before[1]
    assert after[2] == before[2]
    assert result.safe


def test_live_review_returns_gigachat_report(synthetic_application):
    # Arrange
    service = DocumentReviewService()

    # Act
    report = service.review(synthetic_application, allow_external=True)

    # Assert
    assert report.strip()
    assert "Озерцов" not in report
    assert "123456789012" not in report
