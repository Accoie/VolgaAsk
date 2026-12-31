import json
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from document_review import DocumentReviewService, document_review_service
from document_review.schemas import AnonymizationError, ReviewError
from docx import Document
from llm.gigachat import GigaChatError
from llm.volgatech import VolgatechError, VolgatechTimeoutError
from template_contracts.docx_parts import COMPONENT_LABEL


@pytest.fixture
def service(monkeypatch):
    service = DocumentReviewService(gateway=Mock(generate_async=AsyncMock(return_value="Замечаний нет.")))
    monkeypatch.setattr(service.model, "request_json_async", AsyncMock())
    return service


@pytest.fixture
def informal_application(applicant_docx):
    document = Document()
    document.add_paragraph().add_run("Петров Пётр")._r[0].set(COMPONENT_LABEL, "ФИО")
    answer = document.add_paragraph("Прошу оказать помощь в связи с ").add_run("я нищий")._r[0]
    answer.set(COMPONENT_LABEL, "Причина обращения")
    document.paragraphs[-1].add_run(".")
    document.save(applicant_docx)
    return applicant_docx


@pytest.fixture
def style_issue():
    return {
        "id": 1,
        "kind": "style",
        "corrected_line": "Прошу оказать помощь в связи с тяжёлым материальным положением.",
    }


@pytest.mark.asyncio
async def test_missing_issue_kind_stops_external_review(service, informal_application, style_issue):
    issue = {key: value for key, value in style_issue.items() if key != "kind"}
    service.model.request_json_async.side_effect = [{"labels": ["Причина обращения"]}, {"issues": [issue]}]

    with pytest.raises(ReviewError, match="прочитать исправление поля"):
        await service.review(informal_application, allow_external=True)

    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_review_uses_context_but_only_sends_label_and_issue_kind_to_gigachat(
    service, informal_application, style_issue,
):
    service.model.request_json_async.side_effect = [{"labels": ["Причина обращения"]}, {"issues": [style_issue]}]
    service.gateway.generate_async.return_value = "Опишите ситуацию нейтрально."

    report = await service.review(informal_application, allow_external=True)

    assert "Причина обращения" in report
    assert service.model.request_json_async.await_args_list[0].args[1] == ["ФИО", "Причина обращения"]
    request = json.loads(service.model.request_json_async.await_args.args[1])
    assert request["template"] == "[field_0]\nПрошу оказать помощь в связи с [field_1]."
    assert request["answers"] == [
        {
            "id": 1,
            "marker": "[field_1]",
            "field": "Причина обращения",
            "answer": "я нищий",
            "line": "Прошу оказать помощь в связи с я нищий.",
        }
    ]
    assert "«тяжёлым материальным положением»" in report
    external = json.loads(service.gateway.generate_async.await_args.args[0])
    assert external == [{"field": "Причина обращения", "kind": "style"}]


@pytest.mark.asyncio
async def test_external_failure_keeps_wording_feedback_and_allows_retry(service, informal_application, style_issue):
    service.model.request_json_async.side_effect = [{"labels": ["Причина обращения"]}, {"issues": [style_issue]}]
    service.gateway.generate_async.side_effect = GigaChatError("Истекло время ожидания GigaChat.")

    with pytest.raises(ReviewError, match="Причина обращения") as failure:
        await service.review(informal_application, allow_external=True)

    assert "GigaChat" in str(failure.value)
    assert "я нищий" not in str(failure.value)


@pytest.mark.asyncio
async def test_correction_for_hidden_personal_field_is_rejected(service, informal_application):
    issue = {"id": 0, "kind": "grammar", "corrected_line": "другое значение"}
    service.model.request_json_async.side_effect = [{"labels": ["Причина обращения"]}, {"issues": [issue]}]

    with pytest.raises(ReviewError, match="номер поля"):
        await service.review(informal_application, allow_external=True)

    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_changed_template_is_not_proposed_as_field_value(service, informal_application):
    issue = {"id": 1, "kind": "grammar", "corrected_line": "Переписанный бланк."}
    service.model.request_json_async.side_effect = [{"labels": ["Причина обращения"]}, {"issues": [issue]}]

    report = await service.review(informal_application, allow_external=True)

    assert "Переписанный бланк" not in report
    assert "Причина обращения" in report


@pytest.mark.asyncio
async def test_unknown_field_selection_stops_before_sharing_values(service, informal_application):
    service.model.request_json_async.side_effect = [{"labels": ["Несуществующее поле"]}]

    with pytest.raises(ReviewError, match="определить поля"):
        await service.review(informal_application, allow_external=True)

    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_unmarked_template_is_not_reviewed(service, applicant_docx):
    report = await service.review(applicant_docx, allow_external=True)

    assert "нет полей" in report
    service.model.request_json_async.assert_not_awaited()
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_equivalent_spelling_does_not_trigger_a_correction(service, applicant_docx):
    document = Document()
    paragraph = document.add_paragraph("Прошу оказать помощь в связи ")
    paragraph.add_run("с тяжёлым материальным положением")._r[0].set(COMPONENT_LABEL, "Обоснование")
    document.save(applicant_docx)
    issue = {
        "id": 0,
        "kind": "grammar",
        "corrected_line": "Прошу оказать помощь в связи с тяжелым материальным положением",
    }
    service.model.request_json_async.side_effect = [{"labels": ["Обоснование"]}, {"issues": [issue]}]

    report = await service.review(applicant_docx, allow_external=True)

    assert "замечаний нет" in report
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_neutral_answer_needs_no_external_recommendation(service, applicant_docx):
    document = Document()
    answer = document.add_paragraph().add_run("в связи с тяжёлым материальным положением")
    answer._r[0].set(COMPONENT_LABEL, "Обоснование")
    document.save(applicant_docx)
    service.model.request_json_async.side_effect = [{"labels": ["Обоснование"]}, {"issues": []}]

    report = await service.review(applicant_docx, allow_external=True)

    assert "замечаний нет" in report
    service.gateway.generate_async.assert_not_awaited()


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
async def test_anonymization_blocks_when_replacements_remain_invalid(service, applicant_docx):
    # Arrange
    service.model.request_json_async.return_value = {
        "items": [
            {"paragraph_index": 0, "original": "Нет в документе", "replacement": "Соколов Антон"},
        ]
    }

    # Act & Assert
    with pytest.raises(AnonymizationError, match="Модель дважды предложила некорректный набор замен"):
        await service.anonymize_text(applicant_docx)

    # Assert
    assert service.model.request_json_async.call_count == 2
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.parametrize("protected_value", ["150 000 рублей", "12,5%"])
@pytest.mark.asyncio
async def test_anonymization_blocks_replacements_that_touch_financial_values(service, tmp_path, protected_value):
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
        await service.anonymize_text(source)

    # Assert
    service.model.request_json_async.assert_awaited_once()
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_anonymization_blocks_when_anonymization_model_fails(service, applicant_docx):
    # Arrange
    service.model.request_json_async.side_effect = VolgatechError("Модель недоступна")

    # Act & Assert
    with pytest.raises(VolgatechError, match="Модель недоступна"):
        await service.anonymize_text(applicant_docx)

    # Assert
    service.gateway.generate_async.assert_not_awaited()


@pytest.mark.asyncio
async def test_anonymization_rejects_document_over_combined_character_limit(service, tmp_path):
    # Arrange
    source = tmp_path / "long.docx"
    document = Document()
    document.add_paragraph("а" * 5000)
    document.add_paragraph("б" * 5000)
    document.save(source)

    # Act & Assert
    with pytest.raises(AnonymizationError, match="превышает лимит обезличивания"):
        await service.anonymize_text(source)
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
async def test_stored_review_stops_after_repeated_model_timeouts(service, informal_application, tmp_path, monkeypatch):
    # Arrange
    chat_id, file_id = uuid4(), uuid4()
    chat_folder = tmp_path / str(chat_id)
    chat_folder.mkdir()
    informal_application.rename(chat_folder / f"{file_id}.docx")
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
        await service.anonymize_text(applicant_docx)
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
    service.model.request_json_async.side_effect = [{"labels": []}]

    await service.review(applicant_docx, allow_external=True)

    service.gateway.generate_async.assert_not_awaited()
    service.model.request_json_async.assert_awaited_once()
    assert service.model.request_json_async.await_args.args[1] == ["Поле"]
    assert applicant_docx.read_bytes() == original


@pytest.mark.asyncio
async def test_missed_duplicate_blocks_external_review(service, applicant_docx, name_replacement):
    document = Document(applicant_docx)
    document.add_paragraph("Подпись: Петров Пётр")
    document.save(applicant_docx)
    service.model.request_json_async.return_value = name_replacement
    with pytest.raises(AnonymizationError):
        await service.anonymize_text(applicant_docx)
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
        await service.anonymize_text(applicant_docx)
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

    sanitized = await service.anonymize_text(applicant_docx)

    assert body in sanitized


@pytest.mark.asyncio
async def test_signature_cannot_reuse_surname_from_removed_component(service, applicant_docx):
    document = Document()
    document.add_paragraph("Подпись ПЕТРОВ")
    field = document.add_paragraph().add_run("Петров Пётр")
    field._r[0].set("{urn:volgaask:component:v1}label", "Поле")
    document.save(applicant_docx)
    service.model.request_json_async.return_value = {"items": []}

    with pytest.raises(AnonymizationError):
        await service.anonymize_text(applicant_docx)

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
        await service.anonymize_text(applicant_docx)

    service.gateway.generate_async.assert_not_awaited()
