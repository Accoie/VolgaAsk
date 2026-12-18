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
