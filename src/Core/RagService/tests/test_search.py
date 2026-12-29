from unittest.mock import Mock, patch

import pytest
from database.models import Chunk
from database.search import Source
from processing.retriever import DocumentFragmentRetriever


@pytest.fixture
def retriever():
    with patch("processing.retriever.load_cross_encoder"), patch("processing.retriever.Embedder") as embedder:
        search = DocumentFragmentRetriever(Mock(), "test")
    embedder.return_value.embed_text.return_value = [0.2]
    return search


def test_search_embeds_question_once_for_main_and_related_documents(retriever):
    search_repository = retriever.search_repository
    statute = Chunk(id=1, document_id="statute", text="Положение", embedding=[0.1])
    amendment = Chunk(id=2, document_id="amendment", text="Поправка")
    search_repository.find_nearest_chunks.side_effect = [[statute], [amendment], []]
    search_repository.find_amendment_ids.return_value = {"statute": ["amendment"]}
    search_repository.get_document_sources.return_value = {
        key: Source(key, "v1", key) for key in ("statute", "amendment")
    }
    search_repository.find_recent_excerpts.return_value = []
    retriever.reranker.predict.return_value = [1.0]

    document_fragments = retriever.retrieve_document_fragments("Что изменилось?")

    assert [document_fragment.chunk_id for document_fragment in document_fragments] == [1, 2]
    retriever.embedder.embed_text.assert_called_once_with("Что изменилось?")
    retriever.reranker.predict.assert_called_once_with([("Что изменилось?", "Положение")])


def test_amendments_interleave_vector_matches_without_repeating_main_results(retriever):
    repository = retriever.search_repository
    base = Chunk(id=1, document_id="statute", embedding=[0.1])
    existing = Chunk(id=2, document_id="amendment")
    by_question = Chunk(id=3, document_id="amendment")
    by_base = Chunk(id=4, document_id="amendment")
    other = Chunk(id=5, document_id="amendment")
    repository.find_amendment_ids.return_value = {"statute": ["amendment"]}
    repository.find_nearest_chunks.side_effect = [
        [existing, by_question, other],
        [by_base, by_question],
    ]

    expanded = retriever.expand("Какие изменения внесены?", [base, existing], 2)

    assert expanded == [base, existing, by_base, by_question]
    assert [call.args[0] for call in repository.find_nearest_chunks.call_args_list] == [[0.2], [0.1]]
    retriever.reranker.predict.assert_not_called()


def test_amendments_skip_duplicate_matches_and_keep_longer_list():
    first, second = Chunk(id=1), Chunk(id=2)
    rankings = [[first], [first, second], []]

    assert DocumentFragmentRetriever._merge_amendment_matches(rankings, set(), 5) == [first, second]


def test_context_excludes_deleted_documents_in_both_ranked_and_recent_results(retriever):
    search_repository = retriever.search_repository
    obsolete = Chunk(id=1, document_id="removed", text="Устаревший текст")
    current = Chunk(id=2, document_id="current", text="Актуальный текст")
    search_repository.find_recent_excerpts.return_value = [
        Chunk(id=3, document_id="removed", text="Устаревшая выдержка")
    ]
    search_repository.get_document_sources.return_value = {"current": Source("Положение", "v2", "Положение")}

    contexts = retriever.format_contexts([obsolete, current], question="Условия", excerpt_limit=1)

    assert contexts == ["Положение\nАктуальный текст"]


def test_reranking_rejects_incomplete_scores(retriever):
    retriever.search_repository.find_nearest_chunks.return_value = [
        Chunk(id=1, text="Первый"),
        Chunk(id=2, text="Второй"),
    ]
    retriever.reranker.predict.return_value = [0.8]

    with pytest.raises(ValueError):
        retriever.search("Вопрос")
