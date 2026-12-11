from unittest.mock import patch

import httpx

from intent_router import runtime
from intent_router.state import PublishedTemplate


def test_search_reads_matching_templates_from_template_management():
    # Arrange
    url = f"{runtime.TEMPLATE_MANAGEMENT_URL}/templates/search"
    query = "Нужно заявление на отпуск"
    template = {"id": "leave", "title": "Заявление", "description": "", "aliases": ["отпуск"]}
    response = httpx.Response(200, json=[template], request=httpx.Request("POST", url))

    # Act
    with patch.object(runtime.httpx, "post", return_value=response) as post:
        catalog = runtime.find_templates(query)

    # Assert
    post.assert_called_once_with(url, json={"query": query}, timeout=runtime.TEMPLATE_SEARCH_TIMEOUT_SECONDS)
    assert catalog == [PublishedTemplate(**template)]


def test_advance_sends_saved_document_session_to_generator():
    # Arrange
    url = f"{runtime.GENERATOR_URL}/message"
    session = {"template_id": "leave", "state": "COLLECTING_DATA"}
    step = {"answer": "Укажи дату", "session": session, "state": "COLLECTING_DATA", "file": None}
    response = httpx.Response(200, json=step, request=httpx.Request("POST", url))

    # Act
    with patch.object(runtime.httpx, "post", return_value=response) as post:
        result = runtime.advance("Уточняю данные", session, "continue", "leave")

    # Assert
    post.assert_called_once_with(
        url,
        json={"question": "Уточняю данные", "session": session, "mode": "continue", "template_id": "leave"},
        timeout=runtime.DOCUMENT_TIMEOUT_SECONDS,
    )
    assert result == step
