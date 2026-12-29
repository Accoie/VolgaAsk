from unittest.mock import Mock

import pytest
from intent_router.intent import classify_intent
from intent_router.state import MAX_QUESTION_CHARS, ChatChoice, ChatMode, DocumentState, IntentRequest
from llm.conversation import HistoryEntry
from llm.volgatech import VolgatechInvalidResponseError, VolgatechTimeoutError


@pytest.mark.parametrize(
    ("action", "state", "paused"),
    [
        ("continue", DocumentState.AWAITING_DOCUMENT, False),
        ("question", DocumentState.COLLECTING_DATA, False),
        ("document", DocumentState.COLLECTING_DATA, False),
        ("cancel", DocumentState.COLLECTING_DATA, False),
        ("pause", DocumentState.COLLECTING_DATA, False),
        ("resume", DocumentState.COLLECTING_DATA, True),
    ],
)
def test_classifies_available_actions_in_one_request(action, state, paused):
    # Arrange
    request = IntentRequest(question="Реплика", document_state=state, paused=paused)
    predict = Mock(return_value={"action": action, "topic": "", "reply": "Ответ модели"})

    # Act
    decision = classify_intent(request, predict)

    # Assert
    assert decision.action == action
    assert decision.reply == "Ответ модели"
    predict.assert_called_once()
    assert action in predict.call_args.args[2]["properties"]["action"]["enum"]


@pytest.mark.parametrize("unavailable_action", ["continue", "cancel", "pause", "resume", "revise", "unknown"])
def test_unavailable_action_cannot_change_the_draft(unavailable_action):
    request = IntentRequest(question="Что дальше?")
    predict = Mock(return_value={"action": unavailable_action, "topic": ""})
    result = classify_intent(request, predict)
    assert result.action == "question"
    assert result.search_query == request.question


def test_invalid_model_response_is_not_a_valid_clarification():
    request = IntentRequest(question="Порядок перевода")
    predict = Mock(side_effect=VolgatechInvalidResponseError("Некорректный ответ"))
    result = classify_intent(request, predict)
    assert result.action == "question"
    assert result.search_query == request.question


@pytest.mark.parametrize(
    ("mode", "choice", "paused", "expected"),
    [
        (ChatMode.QUESTION, None, False, "question"),
        (ChatMode.DOCUMENT, None, False, "document"),
        (ChatMode.AUTO, ChatChoice.QUESTION, False, "question"),
        (ChatMode.AUTO, ChatChoice.DOCUMENT, False, "document"),
        (ChatMode.AUTO, ChatChoice.DOCUMENT, True, "document"),
    ],
)
def test_explicit_intent_bypasses_model(mode, choice, paused, expected):
    request = IntentRequest(
        question="Продолжим",
        mode=mode,
        choice=choice,
        paused=paused,
        document_state=DocumentState.COLLECTING_DATA,
        routing_question="Заявление на отпуск",
    )
    predict = Mock()
    assert classify_intent(request, predict).action == expected
    predict.assert_not_called()


@pytest.mark.parametrize(
    ("action", "topic", "expected"),
    [
        ("question", "академический отпуск", "академический отпуск"),
        ("document", "академический отпуск", "академический отпуск"),
        ("question", "придуманная тема", ""),
        ("clarify", "академический отпуск", ""),
    ],
)
def test_topic_must_be_quoted_from_history(action, topic, expected):
    request = IntentRequest(
        question="А как?", history=[HistoryEntry(question="Пользователь: академический отпуск", answer="")]
    )
    predict = Mock(return_value={"action": action, "topic": topic, "reply": "Уточнение"})
    assert classify_intent(request, predict).topic == expected


@pytest.mark.parametrize("kind", ["source_request", "explanation", "small_talk", "out_of_scope", "new_question"])
def test_unrelated_rewrite_is_ignored(kind):
    request = IntentRequest(question="Реплика", history=[HistoryEntry(question="Вопрос о стипендии", answer="")])
    predict = Mock(return_value={"action": "question", "kind": kind, "search_query": "Поступление"})
    decision = classify_intent(request, predict)
    assert decision.kind == kind
    assert decision.search_query == (request.question if kind == "new_question" else "")


@pytest.mark.parametrize("kind", ["follow_up", "verification"])
def test_contextual_search_uses_single_call_in_question_mode(kind):
    request = IntentRequest(
        question="А если 85?", history=[HistoryEntry(question="Оценки по РИТМ", answer="")], mode=ChatMode.QUESTION
    )
    query = "Какая оценка соответствует 85 баллам по РИТМ?"
    predict = Mock(return_value={"action": "question", "kind": kind, "search_query": query})
    decision = classify_intent(request, predict)
    assert decision.search_query == "Оценки по РИТМ А если 85?"
    predict.assert_called_once()
    assert predict.call_args.args[2]["properties"]["action"]["enum"] == ["question"]


def test_rewrite_requires_previous_turn():
    prediction = {"action": "question", "kind": "follow_up", "search_query": "Чужая тема"}
    decision = classify_intent(IntentRequest(question="А если 85?"), Mock(return_value=prediction))
    assert decision.search_query == ""


@pytest.mark.parametrize(("remaining", "prefix"), [(0, ""), (1, ""), (8, "Стипенд ")])
def test_followup_keeps_the_start_of_the_topic_and_respects_user_limits(remaining, prefix):
    suffix = "Не менее 85, но меньше 90?"
    question = "А" * (MAX_QUESTION_CHARS - remaining - len(suffix)) + suffix
    history = [HistoryEntry(question="Стипендия", answer=""), HistoryEntry(question="А на первом курсе?", answer="")]
    request = IntentRequest(question=question, history=history)
    predict = Mock(return_value={"action": "question", "kind": "follow_up", "search_query": "Больше 90"})

    result = classify_intent(request, predict)

    assert result.search_query == prefix + question


def test_explicit_question_survives_classifier_timeout_without_changing_document():
    request = IntentRequest(
        question="Какие сроки?", mode=ChatMode.QUESTION, document_state=DocumentState.COLLECTING_DATA
    )
    decision = classify_intent(request, Mock(side_effect=VolgatechTimeoutError("timeout")))

    assert decision.action == "question"
    assert decision.kind == "new_question"
    assert decision.search_query == request.question


@pytest.mark.parametrize("kind", ["follow_up", "verification"])
def test_followup_retains_root_topic_and_latest_constraint(kind):
    history = [
        HistoryEntry(question="Как получить стипендию?", answer="Зависит от успеваемости."),
        HistoryEntry(question="А на первом курсе?", answer="Есть условия."),
    ]
    request = IntentRequest(question="А в магистратуре?", history=history)
    predict = Mock(return_value=dict(action="question", kind=kind, topic="стипендию"))
    query = classify_intent(request, predict).search_query
    assert query == "Как получить стипендию? А на первом курсе? А в магистратуре?"


def test_clarification_button_searches_original_question():
    request = IntentRequest(
        question="Получить ответ", choice=ChatChoice.QUESTION, routing_question="Справка об обучении"
    )
    assert classify_intent(request, Mock()).search_query == request.routing_question


@pytest.mark.parametrize("kind", ["out_of_scope", "follow_up", "new_question"])
def test_question_category_in_action_is_recovered_without_changing_document(kind):
    request = IntentRequest(question="А сколько ещё нужно?")
    decision = classify_intent(request, Mock(return_value={"action": kind}))

    assert decision.action == "question"
    assert decision.kind == kind


def test_document_mode_answers_current_form_without_an_intent_prompt():
    request = IntentRequest(
        question="Ответ на вопрос", mode=ChatMode.DOCUMENT, document_state=DocumentState.COLLECTING_DATA
    )
    assert classify_intent(request, Mock()).action == "continue"


def test_previous_document_cannot_be_revised_by_model():
    request = IntentRequest(
        question="фио сменить надо",
        history=[HistoryEntry(question="Оформи материальную помощь", answer="Документ создан.")],
    )
    predict = Mock(return_value={"action": "revise"})

    result = classify_intent(request, predict)

    assert "revise" not in predict.call_args.args[2]["properties"]["action"]["enum"]
    assert result.action == "question"
    assert result.search_query == request.question
