from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from docx import Document

from document_review import DocumentReviewService
from document_review import document_review_service
from document_review.instructions.legal_and_accounting_review import REVIEW_REQUEST
from document_review.schemas import AnonymizationError, ReviewError
from llm.volgatech import VolgatechError, VolgatechTimeout


@pytest.fixture
def service(monkeypatch):
    service = DocumentReviewService(gateway=Mock(generate_async=AsyncMock()))
    monkeypatch.setattr(service.model, "request_json_async", AsyncMock())
    return service


@pytest.mark.asyncio
async def test_review_sends_anonymized_text_and_returns_report(service, applicant_docx, name_replacement):
    # Arrange
    document = Document(applicant_docx)
    document.add_paragraph("Сумма: 150 000 рублей")
    document.save(applicant_docx)
    service.model.request_json_async.return_value = name_replacement
    service.gateway.generate_async.return_value = "Приложите квитанцию."

    # Act
    report = await service.review(applicant_docx, allow_external=True)

    # Assert
    assert report == "Приложите квитанцию."
    service.model.request_json_async.assert_awaited_once()
    service.gateway.generate_async.assert_awaited_once_with(
        REVIEW_REQUEST.format(text="Заявитель: Соколов Антон\nСумма: 150 000 рублей")
    )


@pytest.mark.asyncio
async def test_anonymize_text_returns_text_without_calling_gigachat(service, applicant_docx, name_replacement):
    # Arrange
    service.model.request_json_async.return_value = name_replacement

    # Act
    result = await service.anonymize_text(applicant_docx)

    # Assert
    assert result == "Заявитель: Соколов Антон"
    service.model.request_json_async.assert_awaited_once()
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_review_requires_explicit_permission(service, applicant_docx):
    # Arrange

    # Act & Assert
    with pytest.raises(ReviewError, match="разрешение"):
        await service.review(applicant_docx)

    # Assert
    service.model.request_json_async.assert_not_awaited()
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_review_blocks_when_replacements_remain_invalid(service, applicant_docx):
    # Arrange
    service.model.request_json_async.return_value = {"items": [
        {"paragraph_index": 0, "original": "Нет в документе", "replacement": "Соколов Антон"},
    ]}

    # Act & Assert
    with pytest.raises(AnonymizationError, match="Модель дважды предложила некорректный набор замен"):
        await service.review(applicant_docx, allow_external=True)

    # Assert
    assert service.model.request_json_async.call_count == 2
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.parametrize("protected_value", ["150 000 рублей", "12,5%"])
@pytest.mark.asyncio
async def test_review_blocks_replacements_that_touch_financial_values(service, tmp_path, protected_value):
    # Arrange
    source = tmp_path / "finance.docx"
    document = Document()
    document.add_paragraph(f"Условия выплаты: {protected_value}.")
    document.save(source)
    service.model.request_json_async.return_value = {"items": [
        {"paragraph_index": 0, "original": protected_value, "replacement": "0"},
    ]}

    # Act & Assert
    with pytest.raises(AnonymizationError, match="Замена затрагивает сумму или ставку"):
        await service.review(source, allow_external=True)

    # Assert
    service.model.request_json_async.assert_awaited_once()
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_review_blocks_when_anonymization_model_fails(service, applicant_docx):
    # Arrange
    service.model.request_json_async.side_effect = VolgatechError("Модель недоступна")

    # Act & Assert
    with pytest.raises(VolgatechError, match="Модель недоступна"):
        await service.review(applicant_docx, allow_external=True)

    # Assert
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_review_rejects_document_over_combined_character_limit(service, tmp_path):
    # Arrange
    source = tmp_path / "long.docx"
    document = Document()
    document.add_paragraph("а" * 5000)
    document.add_paragraph("б" * 5000)
    document.save(source)

    # Act & Assert
    with pytest.raises(AnonymizationError, match="превышает лимит обезличивания"):
        await service.review(source, allow_external=True)
    service.model.request_json_async.assert_not_awaited()
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_stored_document_returns_failure_without_calling_models(service, tmp_path, monkeypatch):
    # Arrange
    monkeypatch.setattr(document_review_service, "STORAGE_ROOT", tmp_path)

    # Act
    status, report = await service.review_stored_document(uuid4(), uuid4(), allow_external=True)

    # Assert
    assert (status, report) == ("failed", "Документ не найден.")
    service.model.request_json_async.assert_not_awaited()
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_stored_review_stops_after_repeated_model_timeouts(service, applicant_docx, tmp_path, monkeypatch):
    # Arrange
    chat_id, file_id = uuid4(), uuid4()
    chat_folder = tmp_path / str(chat_id)
    chat_folder.mkdir()
    applicant_docx.rename(chat_folder / f"{file_id}.docx")
    monkeypatch.setattr(document_review_service, "STORAGE_ROOT", tmp_path)
    monkeypatch.setattr(document_review_service.asyncio, "sleep", AsyncMock())
    service.model.request_json_async.side_effect = VolgatechTimeout("Истекло время ожидания модели.")

    # Act
    status, report = await service.review_stored_document(chat_id, file_id, allow_external=True)

    # Assert
    assert status == "failed"
    assert "Документ доступен для скачивания" in report
    assert service.model.request_json_async.call_count == 3
    service.gateway.generate_async.assert_not_awaited()
