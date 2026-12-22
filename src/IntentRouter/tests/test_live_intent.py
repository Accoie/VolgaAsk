import os

import pytest
from llm.volgatech import VolgatechProvider

from intent_router.intent import classify_intent
from intent_router.state import DocumentState, IntentRequest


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
    request = IntentRequest(question="Дак Петухов же, нет разве?", history=[dict(question=history, answer="")])
    assert classify_intent(request, live_predictor).action == "question"


def test_refusing_an_offer(live_predictor):
    offer = "Я нашёл заявление на отпуск. Заполнить его?"
    request = IntentRequest(
        question="Не надо",
        history=[dict(question="Хочу оформить отпуск.", answer=offer)],
        document_state=DocumentState.AWAITING_DOCUMENT,
        document_message=offer,
    )
    assert classify_intent(request, live_predictor).action == "cancel"


@pytest.mark.parametrize(("question", "expected"), [
    ("Хочу сменить ФИО", "document"),
    ("Я хотел ФИО сменить, а не помощь материальную оформить", "document"),
    ("Имя поменяй на Вася", "revise"),
    ("Как мне на 4 сдать, как можно баллов добрать?", "question"),
])
def test_new_goal_after_completed_file(question, expected, live_predictor):
    request = IntentRequest(question=question, has_previous_document=True)
    assert classify_intent(request, live_predictor).action == expected


def test_unrelated_question_skips_university_search(live_predictor):
    result = classify_intent(IntentRequest(question="Сколько у осла ног?"), live_predictor)
    assert result.action == "question"
    assert result.kind == "out_of_scope"
