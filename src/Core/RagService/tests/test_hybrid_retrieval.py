from unittest.mock import Mock, patch

import pytest

from compare_retrieval import ComparisonRetriever
from database.models import Chunk
from hybrid_search import BM25, fuse_rankings


@pytest.fixture
def retriever():
    with patch("processing.retriever.load_cross_encoder"), patch("processing.retriever.Embedder"):
        search = ComparisonRetriever(Mock(), "test")
    return search


def test_rrf_prefers_shared_candidate_and_breaks_ties_in_vector_order():
    vector_only = Chunk(id=1)
    lexical_only = Chunk(id=2)
    shared = Chunk(id=3)
    duplicate = Chunk(id=3)

    fused = fuse_rankings([vector_only, shared], [lexical_only, duplicate], 3)

    assert fused == [shared, vector_only, lexical_only]


def test_bm25_preserves_input_order_for_ties_at_requested_depth():
    chunks = [Chunk(id=i, text="филиал") for i in range(7)]
    search = BM25(chunks)

    assert search.search("Филиал, филиал", 7) == chunks
    assert search.search("филиал") == chunks[:5]


def test_repeated_query_words_do_not_outweigh_a_better_match():
    first = Chunk(id=1, text="отпуск отпуск")
    second = Chunk(id=2, text="отпуск приказ")
    search = BM25([first, second])
    assert search.search("отпуск " * 20 + "приказ") == [second, first]


def test_empty_vector_search_cannot_reuse_previous_question_candidates(retriever):
    repository = retriever.search_repository
    first = Chunk(id=1, document_id="base", text="отпуск")
    repository.find_nearest_chunks.side_effect = [[first], []]
    repository.find_amendment_ids.return_value = {}
    retriever.reranker.predict.return_value = [1.0]
    lexical = BM25([first])

    previous = retriever.rank_candidates("отпуск", lexical, hybrid=False)
    current = retriever.rank_candidates("перевод", lexical, hybrid=False)

    assert previous.methods["vector"] == [first]
    assert current.methods["vector"] == current.methods["reranked"] == []
    assert current.methods["linked"] == current.methods["equal"] == []
    retriever.reranker.predict.assert_called_once()


def test_hybrid_reranks_once_before_adding_amendments(retriever):
    candidates = [Chunk(id=i, document_id="base", text=str(i), embedding=[i]) for i in range(20)]
    lexical_match = Chunk(id=20, document_id="base", text="20", embedding=[20])
    amendment = Chunk(id=21, document_id="change")

    def find_candidates(vector, limit, documents=None):
        if documents is None:
            return candidates[:limit]
        assert documents == ["change"]
        return [amendment]

    repository = retriever.search_repository
    repository.find_nearest_chunks.side_effect = find_candidates
    repository.find_amendment_ids.return_value = {"base": ["change"]}
    lexical = Mock()
    lexical.search.return_value = [lexical_match]
    retriever.reranker.predict.return_value = list(range(20))

    rankings = retriever.rank_candidates("вопрос", lexical, hybrid=True)
    results = rankings.methods
    fused = rankings.candidates["rrf20"]

    assert results["rrf"][1] is lexical_match
    assert len(fused) == 20
    assert results["rrf_reranked"] == fused[-5:][::-1]
    assert results["rrf_linked"] == results["rrf_reranked"] + [amendment]
    retriever.reranker.predict.assert_called_once()
    retriever.embedder.embed_text.assert_called_once_with("вопрос")
