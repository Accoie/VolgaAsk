import os
from unittest.mock import Mock

import pytest
from document_recognizer import document_recognizer
from document_recognizer.catalog import RecognitionTemplate
from document_recognizer.schemas import ExtractionRequest, PublishedTemplate
from dotenv import load_dotenv
from llm.volgatech import VolgatechProvider
from template_contracts.catalog import TemplateCandidate
from template_contracts.template_models import FieldType, TemplateField

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_RECOGNIZER_LIVE") != "1", reason="Ручная проверка API на синтетических данных"
)


def test_model_identifies_synthetic_template_and_leaves_absent_field_empty(monkeypatch):
    # Arrange
    load_dotenv()
    templates = [
        PublishedTemplate(id="demo_library", revision=2, title="Запрос учебников для группы"),
        PublishedTemplate(id="demo_lab", revision=3, title="Бронирование лаборатории"),
    ]
    candidates = [TemplateCandidate(**template.model_dump(), description="", aliases=[]) for template in templates]
    monkeypatch.setattr(document_recognizer.TemplateCatalogClient, "search", Mock(return_value=candidates))
    fields = [
        TemplateField(key=key, label=label, type=FieldType.STRING)
        for key, label in [("group", "Учебная группа"), ("room", "Номер лаборатории")]
    ]
    template = RecognitionTemplate(title=templates[1].title, fields=fields)
    monkeypatch.setattr(document_recognizer, "load_template", Mock(return_value=template))
    recognizer = document_recognizer.DocumentRecognizer(VolgatechProvider.for_recognition())
    text = "Заявление на бронирование лаборатории. Учебная группа: ТЕСТ-21. Номер лаборатории: ______"

    # Act
    selected = recognizer.select_template(text)
    assert selected is not None
    extracted = recognizer.extract(ExtractionRequest(template_id=selected.id, revision=selected.revision, text=text))

    # Assert
    assert selected == templates[1]
    assert extracted.values == {"group": "ТЕСТ-21", "room": None}
    assert set(extracted.errors) == {"room"}


def test_model_locates_multiline_reason_and_supporting_document(monkeypatch):
    # Arrange
    load_dotenv()
    fields = [
        TemplateField(key="reason", label="Причина обращения", type=FieldType.STRING),
        TemplateField(key="supporting_document", label="Подтверждающий документ", type=FieldType.STRING),
    ]
    template = RecognitionTemplate(
        title="Заявление на материальную помощь",
        fields=fields,
        layout=["Прошу оказать мне материальную помощь в связи {{reason}}\nОснование: {{supporting_document}}"],
    )
    monkeypatch.setattr(document_recognizer, "load_template", Mock(return_value=template))
    recognizer = document_recognizer.DocumentRecognizer(VolgatechProvider.for_recognition())
    text = (
        "Прошу оказать мне материальную помощь в связи Оформление социальной\n"
        "стипендии\n(указывается причина обращения)\n"
        "Основание: Справка учебного отдела № 317 от 14.10.2026\n"
        "(документ, подтверждающий право получения материальной помощи)"
    )

    # Act
    extracted = recognizer.extract(ExtractionRequest(template_id="demo_aid", revision=1, text=text))

    # Assert
    assert extracted.values["reason"] == "Оформление социальной стипендии"
    assert extracted.values["supporting_document"] == "Справка учебного отдела № 317 от 14.10.2026"
    assert extracted.source_lines == {"reason": [0, 1], "supporting_document": [3]}


@pytest.mark.parametrize("structured_output", [False, True])
def test_layout_distinguishes_dates_with_identical_labels(monkeypatch, structured_output):
    load_dotenv()
    template = RecognitionTemplate(
        title="Заявка на использование оборудования",
        fields=[
            TemplateField(key="field_ae2", label="Дата", type=FieldType.DATE),
            TemplateField(key="field_bc7", label="Дата", type=FieldType.DATE),
        ],
        layout=["Выдача {{field_bc7}}\nВозврат {{field_ae2}}"],
    )
    monkeypatch.setattr(document_recognizer, "load_template", Mock(return_value=template))
    provider = VolgatechProvider.for_recognition()
    provider.structured_output = structured_output
    recognizer = document_recognizer.DocumentRecognizer(provider)
    text = "Заявка от 01.02.2026\nВыдача 10.02.2026\nВозврат 17.02.2026"

    extracted = recognizer.extract(ExtractionRequest(template_id="equipment", revision=1, text=text))

    assert extracted.source_lines == {"field_bc7": [1], "field_ae2": [2]}
    assert extracted.values == {"field_bc7": "10.02.2026", "field_ae2": "17.02.2026"}
    assert not extracted.errors
