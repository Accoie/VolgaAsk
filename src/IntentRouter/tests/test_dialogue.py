import os
from unittest.mock import Mock

import pytest

from intent_router.intent import classify_intent
from intent_router.state import ChatChoice, ChatMode, DocumentState, IntentRequest
from llm.volgatech import VolgatechInvalidResponse, VolgatechProvider


@pytest.fixture(scope="module")
def live_predictor():
    if os.getenv("INTENT_TEST_VOLGATECH") != "1":
        pytest.skip("Для проверки на API Волгатеха задайте INTENT_TEST_VOLGATECH=1")
    return VolgatechProvider().request_json


@pytest.mark.parametrize(("question", "expected"), [
    ("А в каком порядке оформляют отпуск?", "question"),
    ("Оформите мне, пожалуйста, отпуск", "document"),
    ("Академический отпуск", "clarify"),
])
def test_information_or_document(question, expected, live_predictor):
    assert classify_intent(IntentRequest(question=question), live_predictor).action == expected


def test_followup_on_university_answer(live_predictor):
    history = "Пользователь: Кто ректор университета?\nАссистент: В этих правилах имя ректора не указано."
    request = IntentRequest(question="Дак Петухов же, нет разве?", history=history)
    assert classify_intent(request, live_predictor).action == "question"


def test_refusing_an_offer(live_predictor):
    offer = "Я нашёл заявление на отпуск. Заполнить его?"
    request = IntentRequest(
        question="Не надо",
        history=f"Пользователь: Хочу оформить отпуск.\nАссистент: {offer}",
        document_state=DocumentState.AWAITING_TEMPLATE_CONFIRMATION,
        document_message=offer,
    )
    assert classify_intent(request, live_predictor).action == "cancel"


@pytest.mark.parametrize(("action", "state", "paused", "has_previous"), [
    ("continue", DocumentState.AWAITING_TEMPLATE_CONFIRMATION, False, False),
    ("question", DocumentState.COLLECTING_DATA, False, False),
    ("document", DocumentState.COLLECTING_DATA, False, False),
    ("cancel", DocumentState.COLLECTING_DATA, False, False),
    ("pause", DocumentState.COLLECTING_DATA, False, False),
    ("resume", DocumentState.COLLECTING_DATA, True, False),
    ("revise", None, False, True),
])
def test_classifies_available_actions_in_one_request(action, state, paused, has_previous):
    # Arrange
    request = IntentRequest(question="Реплика", document_state=state, paused=paused, has_previous_document=has_previous)
    predict = Mock(return_value={"action": action, "topic": ""})

    # Act
    decision = classify_intent(request, predict)

    # Assert
    assert decision.action == action
    predict.assert_called_once()
    assert action in predict.call_args.args[2]["properties"]["action"]["enum"]


@pytest.mark.parametrize("unavailable_action", ["continue", "cancel", "pause", "resume", "revise", "unknown"])
def test_unavailable_action_prompts_clarification(unavailable_action):
    request = IntentRequest(question="Что дальше?")
    predict = Mock(return_value={"action": unavailable_action, "topic": ""})
    assert classify_intent(request, predict).action == "clarify"


def test_invalid_model_response_prompts_clarification():
    request = IntentRequest(question="Порядок перевода")
    predict = Mock(side_effect=VolgatechInvalidResponse("Некорректный ответ"))
    assert classify_intent(request, predict).action == "clarify"


@pytest.mark.parametrize(("mode", "choice", "paused", "expected"), [
    (ChatMode.QUESTION, None, False, "question"),
    (ChatMode.DOCUMENT, None, False, "continue"),
    (ChatMode.REVISE, None, False, "revise"),
    (ChatMode.AUTO, ChatChoice.QUESTION, False, "question"),
    (ChatMode.AUTO, ChatChoice.DOCUMENT, False, "continue"),
    (ChatMode.AUTO, ChatChoice.DOCUMENT, True, "document"),
])
def test_explicit_intent_bypasses_model(mode, choice, paused, expected):
    request = IntentRequest(
        question="Продолжим", mode=mode, choice=choice, paused=paused,
        document_state=DocumentState.COLLECTING_DATA, routing_question="Заявление на отпуск",
    )
    predict = Mock()
    assert classify_intent(request, predict).action == expected
    predict.assert_not_called()


@pytest.mark.parametrize(("action", "topic", "expected"), [
    ("question", "академический отпуск", "академический отпуск"),
    ("document", "академический отпуск", "академический отпуск"),
    ("question", "придуманная тема", ""),
    ("clarify", "академический отпуск", ""),
])
def test_topic_must_be_quoted_from_history(action, topic, expected):
    request = IntentRequest(question="А как?", history="Пользователь: академический отпуск")
    predict = Mock(return_value={"action": action, "topic": topic})
    assert classify_intent(request, predict).topic == expected
