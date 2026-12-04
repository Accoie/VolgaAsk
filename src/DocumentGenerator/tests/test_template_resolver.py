from unittest.mock import Mock

import pytest

from document_generator.errors import ProviderError
from document_generator.templates.resolver import TemplateResolver
from document_generator.templates.schemas import TemplateChoice


@pytest.fixture
def templates():
    return [
        TemplateChoice(id="study_leave", title="Академический отпуск", description="Заявление студента", aliases=["отпуск"]),
        TemplateChoice(id="annual_leave", title="Ежегодный отпуск", description="Заявление сотрудника", aliases=["отпуск"]),
        TemplateChoice(id="refund", title="Возврат средств", description="Заявление на возврат"),
    ]


def test_unique_local_match_skips_model(templates):
    # Arrange
    registry = Mock()
    registry.list_templates.return_value = templates
    provider = Mock()

    # Act
    selected = TemplateResolver(registry, provider).resolve("Нужен возврат средств")

    # Assert
    assert selected == templates[2]
    provider.request_json.assert_not_called()


def test_ambiguous_local_match_asks_model_for_one_template(templates):
    # Arrange
    registry = Mock()
    registry.list_templates.return_value = templates
    provider = Mock()
    provider.request_json.return_value = {"template_id": "annual_leave"}

    # Act
    selected = TemplateResolver(registry, provider).resolve("Оформи отпуск для сотрудника")

    # Assert
    assert selected == templates[1]
    schema = provider.request_json.call_args.args[2]
    assert schema["required"] == ["template_id"]
    assert schema["properties"] == {"template_id": {"enum": ["study_leave", "annual_leave", None]}}


def test_model_can_report_no_matching_template(templates):
    # Arrange
    registry = Mock()
    registry.list_templates.return_value = templates
    provider = Mock()
    provider.request_json.return_value = {"template_id": None}

    # Act & Assert
    assert TemplateResolver(registry, provider).resolve("Нужно заявление на зачисление") is None


def test_model_cannot_select_an_unknown_template(templates):
    # Arrange
    registry = Mock()
    registry.list_templates.return_value = templates
    provider = Mock()
    provider.request_json.return_value = {"template_id": "unknown"}

    # Act & Assert
    with pytest.raises(ProviderError):
        TemplateResolver(registry, provider).resolve("Нужно заявление на зачисление")
