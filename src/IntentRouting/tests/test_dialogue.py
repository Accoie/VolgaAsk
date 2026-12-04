import os

import pytest

from IntentRouting.intent import intent
from IntentRouting.model import ModelUnavailable
from IntentRouting.router import IntentRouter
from IntentRouting.state import Draft, Message, PublishedTemplate


CATALOG = [PublishedTemplate("leave", "Заявление на отпуск", "", ["отпуск"])]


@pytest.fixture(scope="module")
def predict():
    if os.getenv("INTENT_TEST_VOLGATECH") != "1":
        pytest.skip("Для проверки на API Волгатеха задайте INTENT_TEST_VOLGATECH=1")
    from llm.volgatech import VolgatechProvider

    return VolgatechProvider().request_json


def test_followup_on_university_answer(predict):
    history = "Пользователь: Кто ректор университета?\nАссистент: В этих правилах имя ректора не указано."
    decision = intent(Message("Дак Петухов же, нет разве?", Draft(), history=history), CATALOG, predict)
    assert decision.mode == "question"
    assert decision.suggested is None


def test_refusing_an_offer(predict):
    offer = "Я нашёл заявление на отпуск. Заполнить его?"
    draft = Draft({"state": "TEMPLATE_SUGGESTED", "template_id": "leave", "message": offer})
    history = f"Пользователь: Хочу оформить отпуск.\nАссистент: {offer}"
    assert intent(Message("Не надо", draft, history=history), CATALOG, predict).mode == "cancel"


@pytest.mark.parametrize(("question", "expected"), [
    ("А в каком порядке оформляют отпуск?", "question"),
    ("Оформи мне, пожалуйста, отпуск", "document"),
])
def test_information_or_document(question, expected, predict):
    assert intent(Message(question, Draft()), CATALOG, predict).mode == expected


def test_choice_after_model_failure_preserves_topic():
    def unavailable(*_):
        raise ModelUnavailable

    router = IntentRouter(lambda: CATALOG, unavailable, unavailable)
    pending = router.route(Message("Порядок перевода", Draft()))
    chosen = router.route(Message("Получить справочный ответ", Draft.load(pending.draft), choice="question"))
    assert chosen.rag_query == "Порядок перевода"
    assert chosen.draft is None
