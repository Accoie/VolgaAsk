from unittest.mock import MagicMock, Mock

import numpy as np
from sqlalchemy.dialects import postgresql

from template_management.template_search import TemplateIndexer, TemplateSearch, indexer, search
from template_management.template_search.embeddings import EMBEDDING_DIMENSIONS


def test_retrieval_uses_pgvector_distance_and_filters_unpublished_rows(monkeypatch):
    # Arrange
    model = Mock()
    model.encode.return_value = np.ones(EMBEDDING_DIMENSIONS)
    monkeypatch.setattr(search, "embedding_model", lambda: model)
    db = Mock()
    db.execute.return_value.mappings.return_value = []
    session_factory = MagicMock()
    session_factory.begin.return_value.__enter__.return_value = db
    monkeypatch.setattr(search, "sessions", lambda: session_factory)

    # Act
    result = TemplateSearch().search("нужен отпуск", limit=2)

    # Assert
    model.encode.assert_called_once_with("нужен отпуск", prompt_name="search_query")
    statement = db.execute.call_args.args[0].compile(dialect=postgresql.dialect())
    sql = str(statement)
    assert result == []
    assert "ORDER BY form_template_embeddings.embedding <=>" in sql
    assert "form_templates.deleted_at IS NULL" in sql
    assert "form_template_embeddings.title = form_templates.title" in sql
    assert 2 in statement.params.values()


def test_indexer_reuses_embedding_until_title_changes(monkeypatch):
    # Arrange
    db = Mock()
    indexed = indexer.TemplateTitleEmbedding(template_id="leave", title="Отпуск", embedding=[0.0])
    db.get.return_value = indexed
    model = Mock()
    model.encode.return_value = np.ones(EMBEDDING_DIMENSIONS)
    monkeypatch.setattr(indexer, "embedding_model", lambda: model)

    # Act
    template_indexer = TemplateIndexer()
    template_indexer.index_template_title(db, "leave", "Отпуск")
    template_indexer.index_template_title(db, "leave", "Академический отпуск")

    # Assert
    model.encode.assert_called_once_with("Академический отпуск", prompt_name="search_document")
    assert indexed.title == "Академический отпуск"
    assert indexed.embedding == [1.0] * EMBEDDING_DIMENSIONS
    db.add.assert_not_called()
