import os
from unittest.mock import Mock

import pytest

from intent_router.intent import intent
from intent_router.model import ModelUnavailable
from intent_router.router import IntentRouter
from intent_router.state import ChatChoice, Draft, Message, PublishedTemplate


def test_legacy_dialog_state_is_serialized_with_canonical_name():
    # Arrange
    old_document = {"state": "TEMPLATE_SUGGESTED", "template_id": "leave"}

    # Act
    draft = Draft.load({"document": old_document})

    # Assert
    assert draft.save()["document"]["state"] == "AWAITING_TEMPLATE_CONFIRMATION"
    assert old_document["state"] == "TEMPLATE_SUGGESTED"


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

    router = IntentRouter(lambda _: CATALOG, unavailable, unavailable)
    pending = router.route(Message("Порядок перевода", Draft()))
    chosen = router.route(Message("Получить справочный ответ", Draft.load(pending.draft), choice=ChatChoice.QUESTION))
    assert chosen.rag_query == "Порядок перевода"
    assert chosen.draft is None


def test_request_for_a_different_document_replaces_previous_draft():
    # Arrange
    original = Draft({"state": "TEMPLATE_SUGGESTED", "template_id": "refund"})
    suggested = {"state": "AWAITING_TEMPLATE_CONFIRMATION", "template_id": "leave"}
    answer = "Я нашёл документ «Заявление на отпуск». Заполнить его?"
    advance = Mock(return_value={"state": "TEMPLATE_SUGGESTED", "session": suggested, "answer": answer})
    predict = Mock(side_effect=[{"answer": "other"}, {"intent": "document", "template_id": "leave"}])
    router = IntentRouter(lambda _: CATALOG, advance, predict)
    question = "Лучше оформи заявление на отпуск"

    # Act
    result = router.route(Message(question, original))

    # Assert
    advance.assert_called_once_with(question, None, "start", "leave")
    assert Draft.load(result.draft).document == suggested
    assert result.answer == answer


def test_unsuccessful_switch_restores_previous_draft():
    # Arrange
    document = {"state": "COLLECTING_DATA", "template_id": "leave", "values": {"date": "2026-12-04"}}
    original = Draft(document, paused=True)
    answer = "Подходящий шаблон не найден."
    advance = Mock(return_value={
        "state": "AWAITING_DOCUMENT",
        "session": {"state": "AWAITING_DOCUMENT"},
        "answer": answer,
    })
    predict = Mock(return_value={"intent": "document", "template_id": None})
    router = IntentRouter(lambda _: CATALOG, advance, predict)
    question = "Хочу оформить другой документ"

    # Act
    result = router.route(Message(question, original))

    # Assert
    advance.assert_called_once_with(question, None, "start", None)
    assert Draft.load(result.draft) == original
    assert result.answer == answer
    assert result.document is None
