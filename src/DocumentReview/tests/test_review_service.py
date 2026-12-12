from unittest.mock import Mock

import pytest
from docx import Document

from document_review import DocumentReviewService
from document_review.instructions.legal_and_accounting_review import REVIEW_REQUEST
from document_review.schemas import AnonymizationError, ReviewError
from llm.volgatech import VolgatechError


@pytest.fixture
def service(monkeypatch):
    service = DocumentReviewService(gateway=Mock())
    monkeypatch.setattr(service.model, "request_json", Mock())
    return service


def test_review_sends_anonymized_text_and_returns_report(service, applicant_docx, name_replacement):
    # Arrange
    service.model.request_json.return_value = name_replacement
    service.gateway.generate.return_value = "Приложите квитанцию."

    # Act
    report = service.review(applicant_docx, allow_external=True)

    # Assert
    assert report == "Приложите квитанцию."
    service.model.request_json.assert_called_once()
    service.gateway.generate.assert_called_once_with(REVIEW_REQUEST.format(text="Заявитель: Соколов Антон"))


def test_check_anonymizes_without_calling_gigachat(service, applicant_docx, name_replacement):
    # Arrange
    service.model.request_json.return_value = name_replacement

    # Act
    result = service.check(applicant_docx)

    # Assert
    assert result == "Обезличивание выполнено."
    service.model.request_json.assert_called_once()
    service.gateway.generate.assert_not_called()


def test_review_requires_explicit_permission(service, applicant_docx):
    # Arrange

    # Act & Assert
    with pytest.raises(ReviewError, match="разрешение"):
        service.review(applicant_docx)

    # Assert
    service.model.request_json.assert_not_called()
    service.gateway.generate.assert_not_called()


def test_review_blocks_when_replacements_remain_invalid(service, applicant_docx):
    # Arrange
    service.model.request_json.return_value = {"items": [
        {"paragraph_index": 0, "original": "Нет в документе", "replacement": "Соколов Антон"},
    ]}

    # Act & Assert
    with pytest.raises(AnonymizationError, match="Модель дважды предложила некорректный набор замен"):
        service.review(applicant_docx, allow_external=True)

    # Assert
    assert service.model.request_json.call_count == 2
    service.gateway.generate.assert_not_called()


@pytest.mark.parametrize("protected_value", ["150 000 рублей", "12,5%"])
def test_review_blocks_replacements_that_touch_financial_values(service, tmp_path, protected_value):
    # Arrange
    source = tmp_path / "finance.docx"
    document = Document()
    document.add_paragraph(f"Условия выплаты: {protected_value}.")
    document.save(source)
    service.model.request_json.return_value = {"items": [
        {"paragraph_index": 0, "original": protected_value, "replacement": "0"},
    ]}

    # Act & Assert
    with pytest.raises(AnonymizationError, match="Замена затрагивает сумму или ставку"):
        service.review(source, allow_external=True)

    # Assert
    service.model.request_json.assert_called_once()
    service.gateway.generate.assert_not_called()


def test_review_blocks_when_anonymization_model_fails(service, applicant_docx):
    # Arrange
    service.model.request_json.side_effect = VolgatechError("Модель недоступна")

    # Act & Assert
    with pytest.raises(VolgatechError, match="Модель недоступна"):
        service.review(applicant_docx, allow_external=True)

    # Assert
    service.gateway.generate.assert_not_called()
