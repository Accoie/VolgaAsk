import json
from unittest.mock import Mock

import pytest

from document_generator.errors import ProviderError
from document_generator.form_filling.template_selector import TemplateSelector
from document_generator.instructions.template_selection import TEMPLATE_SELECTION_INSTRUCTION
from template_management.template_models import TemplateChoice
from template_management.template_search.search import TemplateCandidate


@pytest.fixture
def candidates():
    return [
        TemplateCandidate(id="refund", revision=3, title="Возврат средств", description="Заявление", aliases=[]),
        TemplateCandidate(id="leave", revision=1, title="Академический отпуск", description="Заявление", aliases=[]),
    ]


def test_sends_ranked_candidates_and_versioned_ids_in_one_request(candidates):
    # Arrange
    template_search = Mock()
    template_search.search.return_value = candidates
    provider = Mock()
    provider.request_json.return_value = {"template_id": "refund__v3", "reply": "Оформляем возврат?"}
    message = "Мне нужно вернуть оплату"

    # Act
    selected, reply = TemplateSelector(template_search, provider).select_template(message)

    # Assert
    expected_choices = [candidate.published_choice() for candidate in candidates]
    assert (selected, reply) == (expected_choices[0], "Оформляем возврат?")
    template_search.search.assert_called_once_with(message)
    provider.request_json.assert_called_once()
    instruction, context_json, schema = provider.request_json.call_args.args
    assert instruction == TEMPLATE_SELECTION_INSTRUCTION
    assert json.loads(context_json) == {
        "catalog": [choice.model_dump() for choice in expected_choices],
        "message": message,
    }
    assert schema["properties"]["template_id"]["enum"] == ["refund__v3", "leave", None]
    assert schema["required"] == ["template_id", "reply"]
    assert schema["additionalProperties"] is False


@pytest.mark.parametrize("candidate_count", [0, 1, 2])
def test_model_can_reject_all_candidates(candidates, candidate_count):
    # Arrange
    template_search = Mock()
    template_search.search.return_value = candidates[:candidate_count]
    provider = Mock()
    provider.request_json.return_value = {"template_id": None, "reply": "  Какой документ вам нужен?  "}

    # Act
    result = TemplateSelector(template_search, provider).select_template("Нужно другое заявление")

    # Assert
    assert result == (None, "Какой документ вам нужен?")
    provider.request_json.assert_called_once()
    _, context_json, schema = provider.request_json.call_args.args
    assert len(json.loads(context_json)["catalog"]) == candidate_count
    assert schema["properties"]["template_id"]["enum"][-1] is None


def test_suggestion_outside_search_results_is_not_sent_to_model(candidates):
    # Arrange
    template_search = Mock()
    template_search.search.return_value = candidates
    provider = Mock()
    provider.request_json.return_value = {"template_id": None, "reply": "Какой документ вам нужен?"}
    suggested = TemplateChoice(id="other", title="Другой шаблон", description="Заявление")

    # Act
    TemplateSelector(template_search, provider).select_template("Нужно заявление", suggested=suggested)

    # Assert
    _, context_json, schema = provider.request_json.call_args.args
    assert [item["id"] for item in json.loads(context_json)["catalog"]] == ["refund__v3", "leave"]
    assert schema["properties"]["template_id"]["enum"] == ["refund__v3", "leave", None]


@pytest.mark.parametrize("model_response", [
    {"template_id": "unknown", "reply": "Подтвердите выбор."},
    {"reply": "Какой документ вам нужен?"},
    {"template_id": "refund__v3", "reply": "  "},
    {"template_id": "refund__v3", "reply": 123},
])
def test_model_response_requires_valid_template_id_and_nonblank_reply(candidates, model_response):
    # Arrange
    template_search = Mock()
    template_search.search.return_value = candidates
    provider = Mock()
    provider.request_json.return_value = model_response

    # Act & Assert
    with pytest.raises(ProviderError):
        TemplateSelector(template_search, provider).select_template("Нужно заявление")
