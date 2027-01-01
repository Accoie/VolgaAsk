from unittest.mock import Mock

import pytest
from intent_router.intent import classify_intent
from intent_router.state import MAX_QUESTION_CHARS, ChatChoice, ChatMode, DocumentState, IntentRequest
from llm.conversation import ConversationTopic, HistoryEntry
from llm.exceptions import VolgatechInvalidResponseError, VolgatechTimeoutError


@pytest.mark.parametrize(
    ("action", "state", "paused"),
    [
        ("continue_document", DocumentState.AWAITING_DOCUMENT, False),
        ("knowledge_question", DocumentState.COLLECTING_DATA, False),
        ("list_templates", None, False),
        ("chat", None, False),
        ("document", DocumentState.COLLECTING_DATA, False),
        ("cancel", DocumentState.COLLECTING_DATA, False),
        ("continue_document", DocumentState.COLLECTING_DATA, True),
    ],
)
def test_classifies_available_actions_in_one_request(action, state, paused):
    # Arrange
    request = IntentRequest(question="Реплика", document_state=state, paused=paused)
    predict = Mock(return_value={"action": action, "topic": ""})

    # Act
    decision = classify_intent(request, predict)

    # Assert
    assert decision.action == action
    assert "reply" not in predict.call_args.args[2]["properties"]
    predict.assert_called_once()
    assert action in predict.call_args.args[2]["properties"]["action"]["enum"]


@pytest.mark.parametrize("unavailable_action", ["continue_document", "cancel", "pause", "resume", "revise", "unknown"])
def test_unavailable_action_cannot_change_the_draft(unavailable_action):
    request = IntentRequest(question="Что дальше?")
    predict = Mock(return_value={"action": unavailable_action, "topic": ""})
    with pytest.raises(VolgatechInvalidResponseError):
        classify_intent(request, predict)


def test_invalid_model_response_is_not_a_valid_clarification():
    request = IntentRequest(question="Порядок перевода")
    predict = Mock(side_effect=VolgatechInvalidResponseError("Некорректный ответ"))
    with pytest.raises(VolgatechInvalidResponseError):
        classify_intent(request, predict)


@pytest.mark.parametrize(
    ("mode", "choice", "paused", "expected"),
    [
        (ChatMode.QUESTION, None, False, "knowledge_question"),
        (ChatMode.DOCUMENT, None, False, "document"),
        (ChatMode.AUTO, ChatChoice.QUESTION, False, "knowledge_question"),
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
        ("knowledge_question", "академический отпуск", "академический отпуск"),
        ("document", "академический отпуск", "академический отпуск"),
        ("knowledge_question", "придуманная тема", ""),
        ("clarify", "академический отпуск", ""),
    ],
)
def test_topic_must_be_quoted_from_history(action, topic, expected):
    request = IntentRequest(
        question="А как?", history=[HistoryEntry(question="Пользователь: академический отпуск", answer="")]
    )
    predict = Mock(return_value={"action": action, "topic": topic})
    assert classify_intent(request, predict).topic == expected


@pytest.mark.parametrize("kind", ["source_request", "explanation", "new_question"])
def test_unrelated_rewrite_is_ignored(kind):
    request = IntentRequest(question="Реплика", history=[HistoryEntry(question="Вопрос о стипендии", answer="")])
    predict = Mock(return_value={"action": "knowledge_question", "kind": kind, "search_query": "Поступление"})
    decision = classify_intent(request, predict)
    assert decision.question_kind == kind
    assert decision.search_query == (request.question if kind == "new_question" else "")


@pytest.mark.parametrize("kind", ["follow_up", "verification"])
def test_contextual_search_uses_single_call_in_question_mode(kind):
    request = IntentRequest(
        question="А если 85?", history=[HistoryEntry(question="Оценки по РИТМ", answer="")], mode=ChatMode.QUESTION
    )
    query = "Какая оценка соответствует 85 баллам по РИТМ?"
    predict = Mock(return_value={"action": "knowledge_question", "kind": kind, "search_query": query})
    decision = classify_intent(request, predict)
    assert decision.search_query == "Оценки по РИТМ А если 85?"
    predict.assert_called_once()
    actions = predict.call_args.args[2]["properties"]["action"]["enum"]
    assert actions == ["knowledge_question", "chat", "list_templates"]


def test_rewrite_requires_previous_turn():
    prediction = {"action": "knowledge_question", "kind": "follow_up", "search_query": "Чужая тема"}
    decision = classify_intent(IntentRequest(question="А если 85?"), Mock(return_value=prediction))
    assert decision.search_query == ""


@pytest.mark.parametrize(("remaining", "prefix"), [(0, ""), (1, ""), (8, "Стипенд ")])
def test_followup_keeps_the_start_of_the_topic_and_respects_user_limits(remaining, prefix):
    suffix = "Не менее 85, но меньше 90?"
    question = "А" * (MAX_QUESTION_CHARS - remaining - len(suffix)) + suffix
    history = [HistoryEntry(question="Стипендия", answer=""), HistoryEntry(question="А на первом курсе?", answer="")]
    request = IntentRequest(question=question, history=history)
    predict = Mock(return_value={"action": "knowledge_question", "kind": "follow_up", "search_query": "Больше 90"})

    result = classify_intent(request, predict)

    assert result.search_query == prefix + question


def test_timeout_does_not_send_unclassified_text_to_search():
    request = IntentRequest(
        question="Какие сроки?", mode=ChatMode.QUESTION, document_state=DocumentState.COLLECTING_DATA
    )
    with pytest.raises(VolgatechTimeoutError):
        classify_intent(request, Mock(side_effect=VolgatechTimeoutError("timeout")))


@pytest.mark.parametrize("kind", ["follow_up", "verification"])
def test_followup_retains_root_topic_and_latest_constraint(kind):
    history = [
        HistoryEntry(question="Как получить стипендию?", answer="Зависит от успеваемости."),
        HistoryEntry(question="А на первом курсе?", answer="Есть условия."),
    ]
    request = IntentRequest(question="А в магистратуре?", history=history)
    predict = Mock(return_value=dict(action="knowledge_question", kind=kind, topic="стипендию"))
    query = classify_intent(request, predict).search_query
    assert query == "Как получить стипендию? А на первом курсе? А в магистратуре?"


def test_clarification_button_searches_original_question():
    request = IntentRequest(
        question="Получить ответ", choice=ChatChoice.QUESTION, routing_question="Справка об обучении"
    )
    assert classify_intent(request, Mock()).search_query == request.routing_question


@pytest.mark.parametrize("kind", ["follow_up", "new_question"])
def test_question_category_in_action_is_recovered_without_changing_document(kind):
    request = IntentRequest(question="А сколько ещё нужно?")
    decision = classify_intent(request, Mock(return_value={"action": kind}))

    assert decision.action == "knowledge_question"
    assert decision.question_kind == kind


@pytest.mark.parametrize("has_input", [True, False])
def test_document_mode_distinguishes_form_input_from_returning_to_draft(has_input):
    request = IntentRequest(
        question="Ответ на вопрос", mode=ChatMode.DOCUMENT, document_state=DocumentState.COLLECTING_DATA
    )
    predict = Mock(return_value={"action": "continue_document", "has_form_input": has_input})
    decision = classify_intent(request, predict)
    assert decision.has_form_input is has_input
    available = predict.call_args.args[2]["properties"]["action"]["enum"]
    assert "pause" not in available and "resume" not in available


def test_previous_document_cannot_be_revised_by_model():
    request = IntentRequest(
        question="фио сменить надо",
        history=[HistoryEntry(question="Оформи материальную помощь", answer="Документ создан.")],
    )
    predict = Mock(return_value={"action": "revise"})

    with pytest.raises(VolgatechInvalidResponseError):
        classify_intent(request, predict)

    assert "revise" not in predict.call_args.args[2]["properties"]["action"]["enum"]


def test_general_followup_uses_previous_answer_without_document_search():
    previous = HistoryEntry(
        question="Напиши Hello World", answer="Пример на Python", kind=ConversationTopic.CONVERSATION
    )
    request = IntentRequest(question="а на C++?", history=[previous])
    predict = Mock(return_value={"action": "knowledge_question", "kind": "follow_up"})
    result = classify_intent(request, predict)
    assert previous.answer in predict.call_args.args[1]
    assert result.question_kind == "follow_up"
    assert result.action == "chat"
    assert not result.search_query


def test_invalid_result_retries_classification_before_using_search():
    predict = Mock(side_effect=[
        {"action": "unknown"},
        {"action": "list_templates"},
    ])
    decision = classify_intent(IntentRequest(question="Какие бланки есть?"), predict)
    assert predict.call_count == 2
    assert decision.action == "list_templates"
    assert not decision.search_query


def test_followup_preserves_conversation_but_new_university_question_starts_search():
    previous = HistoryEntry(question="Что ты умеешь?", answer="Ответ", kind=ConversationTopic.CONVERSATION)
    request = IntentRequest(question="А ещё?", history=[previous])
    predict = Mock(return_value={"action": "chat", "kind": "follow_up"})
    assert classify_intent(request, predict).action == "chat"

    request = IntentRequest(question="Как начисляют баллы?", history=[previous])
    predict = Mock(return_value={"action": "knowledge_question", "kind": "new_question"})
    decision = classify_intent(request, predict)
    assert decision.action == "knowledge_question"
    assert decision.search_query == request.question


@pytest.mark.parametrize("prediction", [
    {"action": []},
    {"action": "chat", "kind": []},
    {"action": "knowledge_question", "kind": "conversation"},
])
def test_invalid_classification_retries_without_falling_back_to_search(prediction):
    predict = Mock(side_effect=[prediction, {"action": "chat", "kind": "small_talk"}])
    decision = classify_intent(IntentRequest(question="Привет"), predict)
    assert decision.action == "chat"
    assert decision.question_kind == "small_talk"
    assert not decision.search_query
    assert predict.call_count == 2
