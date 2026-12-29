from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from document_review import DocumentReviewService, document_review_service
from document_review.schemas import AnonymizationError, ReviewError
from docx import Document
from llm.volgatech import VolgatechError, VolgatechTimeoutError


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
    service.gateway.generate_async.assert_awaited_once()
    sent = service.gateway.generate_async.await_args.args[0]
    assert "Соколов Антон" in sent and "150 000 рублей" in sent
    assert "Петров Пётр" not in sent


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
    service.model.request_json_async.return_value = {
        "items": [
            {"paragraph_index": 0, "original": "Нет в документе", "replacement": "Соколов Антон"},
        ]
    }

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
    service.model.request_json_async.return_value = {
        "items": [
            {"paragraph_index": 0, "original": protected_value, "replacement": "0"},
        ]
    }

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
    service.model.request_json_async.side_effect = VolgatechTimeoutError("Истекло время ожидания модели.")

    # Act
    status, report = await service.review_stored_document(chat_id, file_id, allow_external=True)

    # Assert
    assert status == "failed"
    assert "Документ доступен для скачивания" in report
    assert service.model.request_json_async.call_count == 3
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_empty_replacements_do_not_authorize_unmarked_text(service, applicant_docx):
    service.model.request_json_async.return_value = {"items": []}
    with pytest.raises(AnonymizationError):
        await service.review(applicant_docx, allow_external=True)
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_marked_values_are_removed_from_both_model_inputs_but_not_the_original(service, applicant_docx):
    document = Document()
    document.add_paragraph("Заявление")
    cells = document.add_table(1, 1).cell(0, 0)
    paragraphs = [
        cells.paragraphs[0],
        document.sections[0].header.paragraphs[0],
        document.sections[0].footer.paragraphs[0],
    ]
    private = ["+7 000 000-00-00", "Иванов Иван", "Секретный адрес"]
    for paragraph, value in zip(paragraphs, private, strict=True):
        paragraph.add_run(value)._r[0].set("{urn:volgaask:component:v1}label", "Поле")
    document.save(applicant_docx)
    original = applicant_docx.read_bytes()
    service.model.request_json_async.return_value = {"items": []}

    await service.review(applicant_docx, allow_external=True)

    service.gateway.generate_async.assert_awaited_once()
    inputs = [
        str(service.model.request_json_async.await_args.args[1]),
        service.gateway.generate_async.await_args.args[0],
    ]
    for text in inputs:
        assert "Заявление" in text
        assert all(value not in text for value in private)
    assert applicant_docx.read_bytes() == original


@pytest.mark.asyncio
async def test_missed_duplicate_blocks_external_review(service, applicant_docx, name_replacement):
    document = Document(applicant_docx)
    document.add_paragraph("Подпись: Петров Пётр")
    document.save(applicant_docx)
    service.model.request_json_async.return_value = name_replacement
    with pytest.raises(AnonymizationError):
        await service.review(applicant_docx, allow_external=True)
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("replacement", ["Соколов Антон", "Петров Антон"])
async def test_remaining_family_name_blocks_external_review(service, applicant_docx, name_replacement, replacement):
    document = Document(applicant_docx)
    if replacement == "Соколов Антон":
        document.add_paragraph("Подпись: Петров")
    document.save(applicant_docx)
    name_replacement["items"][0]["replacement"] = replacement
    service.model.request_json_async.return_value = name_replacement

    with pytest.raises(AnonymizationError):
        await service.review(applicant_docx, allow_external=True)
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("value", "body"),
    [
        ("2", "Приказ от 12.06.2026"),
        ("очная", "Заочная форма недоступна"),
        ("в связи с болезнью", "Прошу продлить срок в связи с указанными обстоятельствами"),
    ],
)
async def test_unrelated_fragment_does_not_block_marked_form(service, applicant_docx, value, body):
    document = Document()
    document.add_paragraph(body)
    field = document.add_paragraph().add_run(value)
    field._r[0].set("{urn:volgaask:component:v1}label", "Поле")
    document.save(applicant_docx)
    service.model.request_json_async.return_value = {"items": []}

    await service.review(applicant_docx, allow_external=True)

    service.gateway.generate_async.assert_awaited_once()
    assert body in service.gateway.generate_async.await_args.args[0]


@pytest.mark.asyncio
async def test_signature_cannot_reuse_surname_from_removed_component(service, applicant_docx):
    document = Document()
    document.add_paragraph("Подпись ПЕТРОВ")
    field = document.add_paragraph().add_run("Петров Пётр")
    field._r[0].set("{urn:volgaask:component:v1}label", "Поле")
    document.save(applicant_docx)
    service.model.request_json_async.return_value = {"items": []}

    with pytest.raises(AnonymizationError):
        await service.review(applicant_docx, allow_external=True)

    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("private", "duplicate"),
    [
        (["1234", "567890"], "Паспорт: 1234 567890"),
        (["567890"], "1234 567890 01.02.2000"),
        (["+7 (000) 111-22-33"], "2. +7 000 111 22 33"),
        (["1234567890"], "Реквизиты: 1234\u00a0567890"),
    ],
)
async def test_adjacent_numeric_fields_cannot_hide_a_duplicate(service, applicant_docx, private, duplicate):
    document = Document()
    paragraph = document.add_paragraph()
    for value in private:
        paragraph.add_run(value)._r[0].set("{urn:volgaask:component:v1}label", "Поле")
        paragraph.add_run(" ")
    document.add_paragraph(duplicate)
    document.save(applicant_docx)
    service.model.request_json_async.return_value = {"items": []}

    with pytest.raises(AnonymizationError):
        await service.review(applicant_docx, allow_external=True)

    service.gateway.generate_async.assert_not_awaited()
