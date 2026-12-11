from unittest.mock import Mock

import pytest

from document_review import DocumentReviewService
from document_review.instructions.legal_and_accounting_review import REVIEW_REQUEST
from document_review.schemas import ReviewError
from llm.volgatech import VolgatechError


@pytest.fixture
def service(monkeypatch):
    service = DocumentReviewService(gateway=Mock())
    monkeypatch.setattr(service.model, "request_json", Mock())
    return service


def test_review_sends_anonymized_text_and_returns_report(service, applicant_docx, name_replacement):
    # Arrange
    service.model.request_json.side_effect = [name_replacement, {"verdict": "safe"}]
    service.gateway.generate.return_value = "Приложите квитанцию."

    # Act
    report = service.review(applicant_docx, allow_external=True)

    # Assert
    assert report == "Приложите квитанцию."
    service.gateway.generate.assert_called_once_with(REVIEW_REQUEST.format(text="Заявитель: Соколов Антон"))


def test_check_validates_without_calling_gigachat(service, applicant_docx, name_replacement):
    # Arrange
    service.model.request_json.side_effect = [name_replacement, {"verdict": "safe"}]

    # Act
    result = service.check(applicant_docx)

    # Assert
    assert result.safe
    assert result.verdict == "safe"
    service.gateway.generate.assert_not_called()


def test_review_requires_explicit_permission(service, applicant_docx):
    # Arrange

    # Act & Assert
    with pytest.raises(ReviewError, match="разрешение"):
        service.review(applicant_docx)

    # Assert
    service.model.request_json.assert_not_called()
    service.gateway.generate.assert_not_called()


@pytest.mark.parametrize("verdict", ["leak", "content_changed", "uncertain"])
def test_review_blocks_when_checker_rejects_copy(service, applicant_docx, name_replacement, verdict):
    # Arrange
    service.model.request_json.side_effect = [name_replacement, {"verdict": verdict}]

    # Act & Assert
    with pytest.raises(ReviewError, match="заблокирована"):
        service.review(applicant_docx, allow_external=True)

    # Assert
    service.gateway.generate.assert_not_called()


@pytest.mark.parametrize("invalid", ["verdict: safe", "", "Ошибка"])
def test_review_blocks_when_verdict_remains_invalid(service, applicant_docx, name_replacement, invalid):
    # Arrange
    service.model.request_json.side_effect = [name_replacement, {"verdict": invalid}, {"verdict": invalid}]

    # Act & Assert
    with pytest.raises(ReviewError, match="заблокирована"):
        service.review(applicant_docx, allow_external=True)

    # Assert
    service.gateway.generate.assert_not_called()


def test_review_blocks_when_checker_model_fails(service, applicant_docx, name_replacement):
    # Arrange
    service.model.request_json.side_effect = [name_replacement, VolgatechError("Модель недоступна")]

    # Act & Assert
    with pytest.raises(ReviewError, match="Модель недоступна"):
        service.review(applicant_docx, allow_external=True)

    # Assert
    service.gateway.generate.assert_not_called()


def test_review_blocks_when_anonymization_model_fails(service, applicant_docx):
    # Arrange
    service.model.request_json.side_effect = VolgatechError("Модель недоступна")

    # Act & Assert
    with pytest.raises(VolgatechError, match="Модель недоступна"):
        service.review(applicant_docx, allow_external=True)

    # Assert
    service.gateway.generate.assert_not_called()
