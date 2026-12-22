from unittest.mock import MagicMock, Mock

import pytest

from template_management.template_search import TemplateIndexer, TemplateSearch, indexer, search
from llm.embeddings import EMBEDDING_DIMENSIONS


@pytest.mark.parametrize(("query", "limit"), [("  ", 2), ("отпуск", 0)])
def test_empty_search_does_not_call_the_embedding_service(monkeypatch, query, limit):
    model = Mock()
    monkeypatch.setattr(search, "Embedder", lambda: model)

    assert TemplateSearch().search(query, limit=limit) == []
    model.embed_text.assert_not_called()


def test_indexer_reuses_embedding_until_title_changes(monkeypatch):
    # Arrange
    connection = MagicMock()
    connection.__enter__.return_value.scalar.return_value = "Отпуск"
    monkeypatch.setattr(indexer, "sessions", lambda: lambda: connection)

    def embed(titles):
        connection.__exit__.assert_called()
        return [[1.0] * EMBEDDING_DIMENSIONS]

    model = Mock()
    model.embed_batch.side_effect = embed
    monkeypatch.setattr(indexer, "Embedder", lambda: model)

    assert TemplateIndexer.prepare_embedding("leave", "Отпуск") is None
    connection.reset_mock()
    title = "Академический отпуск"
    vector = TemplateIndexer.prepare_embedding("leave", title)
    db = Mock()
    TemplateIndexer.store_embedding(db, "leave", title, vector)

    model.embed_batch.assert_called_once_with([title])
    indexed = db.merge.call_args.args[0]
    assert indexed.title == title
    assert indexed.embedding == [1.0] * EMBEDDING_DIMENSIONS
