from unittest.mock import Mock

import pytest

from document_generator.errors import ProviderError
from document_generator.form_filling.template_selector import TemplateSelector
from document_generator.instructions.template_selection import TEMPLATE_SELECTION_INSTRUCTION
from template_management.template_models import TemplateChoice


@pytest.fixture
def templates():
    return [
        TemplateChoice(id="study_leave", title="Академический отпуск", description="Заявление студента", aliases=["отпуск"]),
        TemplateChoice(id="annual_leave", title="Ежегодный отпуск", description="Заявление сотрудника", aliases=["отпуск"]),
        TemplateChoice(id="refund", title="Возврат средств", description="Заявление на возврат"),
    ]


def test_unique_local_match_gets_offer_in_one_call(templates):
    # Arrange
    template_repository = Mock()
    template_repository.list_templates.return_value = templates
    provider = Mock()
    provider.request_json.return_value = {"template_id": "refund", "reply": "Оформляем возврат?"}

    # Act
    selected, reply = TemplateSelector(template_repository, provider).select_template("Нужен возврат средств")

    # Assert
    assert selected == templates[2]
    assert reply == "Оформляем возврат?"
    provider.request_json.assert_called_once()
    instruction, _, schema = provider.request_json.call_args.args
    assert instruction == TEMPLATE_SELECTION_INSTRUCTION
    assert schema["properties"]["template_id"]["enum"] == ["refund"]


def test_ambiguous_local_match_asks_model_for_one_template(templates):
    # Arrange
    template_repository = Mock()
    template_repository.list_templates.return_value = templates
    provider = Mock()
    provider.request_json.return_value = {"template_id": "annual_leave", "reply": "Оформляем ежегодный отпуск?"}

    # Act
    selected, reply = TemplateSelector(template_repository, provider).select_template("Оформи отпуск для сотрудника")

    # Assert
    assert selected == templates[1]
    schema = provider.request_json.call_args.args[2]
    assert reply == "Оформляем ежегодный отпуск?"
    assert schema["required"] == ["template_id", "reply"]
    assert schema["properties"]["template_id"]["enum"] == ["study_leave", "annual_leave", None]


def test_model_can_report_no_matching_template(templates):
    # Arrange
    template_repository = Mock()
    template_repository.list_templates.return_value = templates
    provider = Mock()
    provider.request_json.return_value = {"template_id": None, "reply": "Уточни документ."}

    # Act & Assert
    result = TemplateSelector(template_repository, provider).select_template("Нужно заявление на зачисление")
    assert result == (None, "Уточни документ.")


def test_model_cannot_select_an_unknown_template(templates):
    # Arrange
    template_repository = Mock()
    template_repository.list_templates.return_value = templates
    provider = Mock()
    provider.request_json.return_value = {"template_id": "unknown"}

    # Act & Assert
    with pytest.raises(ProviderError):
        TemplateSelector(template_repository, provider).select_template("Нужно заявление на зачисление")
