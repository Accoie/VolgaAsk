import os

import pytest
from intent_router.intent import classify_intent
from intent_router.state import DocumentState, IntentRequest
from llm.conversation import HistoryEntry
from llm.volgatech import VolgatechProvider


@pytest.fixture(scope="module")
def live_predictor():
    if os.getenv("INTENT_TEST_VOLGATECH") != "1":
        pytest.skip("Для проверки на API Волгатеха задайте INTENT_TEST_VOLGATECH=1")
    return VolgatechProvider().request_json


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("А в каком порядке оформляют отпуск?", "knowledge_question"),
        ("Оформите мне, пожалуйста, отпуск", "document"),
        ("Академический отпуск", "clarify"),
        ("Какие документы ты можешь создать, перечисли все", "list_templates"),
        ("Какие документы нужны для поступления?", "knowledge_question"),
        ("Как оформить справку?", "knowledge_question"),
        ("Кто ты и что умеешь?", "chat"),
    ],
)
def test_information_or_document(question, expected, live_predictor):
    assert classify_intent(IntentRequest(question=question), live_predictor).action == expected


def test_followup_on_university_answer(live_predictor):
    history = "Пользователь: Кто ректор университета?\nАссистент: В этих правилах имя ректора не указано."
    request = IntentRequest(question="Дак Петухов же, нет разве?", history=[HistoryEntry(question=history, answer="")])
    assert classify_intent(request, live_predictor).action == "knowledge_question"


def test_refusing_an_offer(live_predictor):
    offer = "Я нашёл заявление на отпуск. Заполнить его?"
    request = IntentRequest(
        question="Не надо",
        history=[HistoryEntry(question="Хочу оформить отпуск.", answer=offer)],
        document_state=DocumentState.AWAITING_DOCUMENT,
        document_message=offer,
    )
    assert classify_intent(request, live_predictor).action == "cancel"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Хочу сменить ФИО", "document"),
        ("фио сменить надо", "document"),
        ("Я хотел ФИО сменить, а не помощь материальную оформить", "document"),
        ("Как мне на 4 сдать, как можно баллов добрать?", "knowledge_question"),
    ],
)
def test_new_goal_after_completed_file(question, expected, live_predictor):
    request = IntentRequest(
        question=question,
        history=[
            HistoryEntry(question="Оформи материальную помощь", answer="Заявление на материальную помощь создано.")
        ],
    )
    assert classify_intent(request, live_predictor).action == expected


def test_financial_aid_reason_cannot_change_without_revision_button(live_predictor):
    request = IntentRequest(
        question="Смени причину обращения на «покупка лекарств»",
        history=[
            HistoryEntry(question="Оформи материальную помощь", answer="Заявление на материальную помощь создано.")
        ],
    )
    assert classify_intent(request, live_predictor).action != "revise"


def test_unrelated_question_skips_university_search(live_predictor):
    result = classify_intent(IntentRequest(question="Сколько у осла ног?"), live_predictor)
    assert result.action == "chat"
    assert result.question_kind == "new_question"


@pytest.mark.parametrize(("question", "has_input"), [("Вернёмся к оформлению", False), ("ПС-43", True)])
def test_return_to_draft_or_supply_value(question, has_input, live_predictor):
    request = IntentRequest(
        question=question, paused=True, document_state=DocumentState.COLLECTING_DATA,
        document_message="Укажите учебную группу.",
    )
    decision = classify_intent(request, live_predictor)
    assert decision.action == "continue_document"
    assert decision.has_form_input is has_input
