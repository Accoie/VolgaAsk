from unittest.mock import Mock, patch

import pytest
from configs.config import RerankerOptions
from database.models import Chunk
from database.search import Source
from processing.retriever import DocumentFragmentRetriever
from pydantic import ValidationError


def test_reranker_settings_control_model_and_candidate_pool(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDER", "local")
    monkeypatch.setenv("RERANKER_MODEL", "test/small")
    monkeypatch.setenv("RERANKER_CANDIDATE_MULTIPLIER", "3")
    repository = Mock()
    repository.find_nearest_chunks.return_value = []
    with patch("processing.chunk_reranker.load_cross_encoder") as load, patch("processing.retriever.Embedder") as embed:
        search = DocumentFragmentRetriever(repository)
    embed.return_value.embed_text.return_value = [0.2]

    assert search.search("Вопрос", top_k=5) == []
    load.assert_called_once_with("test/small")
    repository.find_nearest_chunks.assert_called_once_with([0.2], 15)


def _score_year_matches(pairs, **kwargs):
    return [float("2026" in text) for _, text in pairs]


def test_focused_search_scores_excerpts_and_returns_original_chunk(retriever, score_pairs):
    candidates = [Chunk(id=i, text=f"Раздел {i}") for i in range(20)]
    target = candidates[13]
    target.text = "Введение. " * 60 + "Стипендия за 2026 год"
    retriever.search_repository.find_nearest_chunks.return_value = candidates
    score_pairs.side_effect = _score_year_matches

    results = retriever.search("Стипендии в 2026 году")

    excerpts = [text for _, text in score_pairs.call_args.args[0]]
    retriever.search_repository.find_nearest_chunks.assert_called_once_with([0.2], 20)
    assert len(excerpts) == 12
    assert target.text[-170:] in excerpts
    assert target in results
    assert target.text.startswith("Введение")


def test_focused_search_respects_requested_depth_and_breaks_ties(retriever, score_pairs):
    chunks = [Chunk(id=i, text=f"Положение {i}") for i in range(20)]
    retriever.search_repository.find_nearest_chunks.return_value = chunks
    score_pairs.return_value = [0.5] * 15
    assert retriever.search("?", top_k=15) == chunks[:15]


def test_model_rank_has_twice_the_weight_of_preselection(retriever, score_pairs):
    chunks = [Chunk(id=i, text=str(i)) for i in range(4)]
    retriever.search_repository.find_nearest_chunks.return_value = chunks
    score_pairs.return_value = [0.3, 0.1, 0.2, 0.4]
    results = retriever.search("Вопрос")
    assert [chunk.id for chunk in results] == [0, 3, 2, 1]


def test_disabled_focus_preserves_full_reranking(monkeypatch):
    monkeypatch.setenv("RERANKER_FOCUSED", "false")
    monkeypatch.setenv("SEARCH_PROVIDER", "local")
    chunks = [Chunk(id=i, text=str(i) * 200) for i in range(20)]
    repository = Mock()
    repository.find_nearest_chunks.return_value = chunks
    with patch("processing.chunk_reranker.load_cross_encoder") as load, patch("processing.retriever.Embedder"):
        load.return_value.predict.return_value = list(range(20))
        search = DocumentFragmentRetriever(repository)
        assert search.search("Вопрос") == chunks[-5:][::-1]
        pairs = load.return_value.predict.call_args.args[0]
        assert pairs == [("Вопрос", chunk.text) for chunk in chunks]


@pytest.mark.parametrize("value", ["0", "-1", "1.5"])
def test_invalid_candidate_multiplier_fails_at_startup(monkeypatch, value):
    monkeypatch.setenv("RERANKER_CANDIDATE_MULTIPLIER", value)
    with pytest.raises(ValidationError):
        RerankerOptions.from_environment()


@pytest.fixture
def retriever(score_pairs, query_embedder):
    return DocumentFragmentRetriever(Mock())


def test_search_embeds_question_once_for_main_and_related_documents(retriever, score_pairs):
    search_repository = retriever.search_repository
    statute = Chunk(id=1, document_id="statute", text="Положение", embedding=[0.1])
    amendment = Chunk(id=2, document_id="amendment", text="Поправка")
    search_repository.find_nearest_chunks.side_effect = [[statute], [amendment], []]
    search_repository.find_amendment_ids.return_value = {"statute": ["amendment"]}
    search_repository.get_document_sources.return_value = {
        key: Source(key, "v1", key) for key in ("statute", "amendment")
    }
    search_repository.find_recent_excerpts.return_value = []
    score_pairs.return_value = [1.0]

    document_fragments = retriever.retrieve_document_fragments("Что изменилось?")

    assert [document_fragment.chunk_id for document_fragment in document_fragments] == [1, 2]
    retriever.embedder.embed_text.assert_called_once_with("Что изменилось?")
    assert score_pairs.call_args.args[0] == [("Что изменилось?", "Положение")]


def test_amendments_interleave_vector_matches_without_repeating_main_results(retriever, score_pairs):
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
    score_pairs.assert_not_called()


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


def test_reranking_rejects_incomplete_scores(retriever, score_pairs):
    retriever.search_repository.find_nearest_chunks.return_value = [
        Chunk(id=1, text="Первый"),
        Chunk(id=2, text="Второй"),
    ]
    score_pairs.return_value = [0.8]

    with pytest.raises(ValueError):
        retriever.search("Вопрос")


def test_cloud_ranking_matches_scores_to_original_chunks(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDER", "hf")
    monkeypatch.setenv("HF_TOKEN", "test-token")
    repository = Mock()
    chunks = [Chunk(id=i, document_id="doc", text=str(i), embedding=[0.1]) for i in range(2)]
    repository.find_nearest_chunks.return_value = chunks
    with patch("processing.chunk_reranker.load_cross_encoder") as load, patch("processing.retriever.Embedder"):
        search = DocumentFragmentRetriever(repository)
    load.assert_not_called()
    with patch("llm.hf_inference.httpx.post") as post:
        post.return_value.json.return_value = [{"index": 1, "score": 0.9}, {"index": 0, "score": 0.1}]
        assert search.search("query") == chunks[::-1]
        post.return_value.json.return_value = [{"index": 1, "score": 0.9}, {"index": 1, "score": 0.1}]
        with pytest.raises(ValueError, match="indices"):
            search.search("query")
