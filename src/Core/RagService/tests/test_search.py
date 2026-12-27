import asyncio
import json
import os
from unittest.mock import Mock, patch

import pytest

from evaluate_rag import evaluate_generation, evaluate_retrieval, summarize
from database.models import Chunk
from database.search import Source
from processing.generator import AnswerGenerator
from processing.retriever import DocumentFragmentRetriever
from search_fixture import AMENDMENT, DATASET, STATUTE, FixtureSearch, build_retriever, load_gold


@pytest.fixture(scope="module")
def corpus():
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    search_repository = FixtureSearch()
    gold = load_gold(search_repository, dataset["documents"], dataset["cases"])
    return dataset, search_repository, gold


@pytest.mark.skipif(not os.getenv("EMBEDDINGS_URL"), reason="Set EMBEDDINGS_URL for corpus retrieval")
def test_statute_search_includes_relevant_amendment(corpus):
    dataset, search_repository, gold = corpus
    case = next(case for case in dataset["cases"] if case["id"] == "U05")
    retriever = build_retriever(search_repository)
    results, contexts = evaluate_retrieval(retriever, [case], gold, AMENDMENT, with_generation=True)
    assert results[0]["top5"]["hit_rate"]
    assert results[0]["amendment_hit_expanded"]
    assert results[0]["expanded_recall"] >= results[0]["top5"]["recall"]
    statute_chunk = next(chunk for chunk in gold[case["id"]] if chunk.document_id == STATUTE)
    expanded = retriever.expand(case["question"], [statute_chunk], 5)
    assert any(chunk.document_id == AMENDMENT for chunk in expanded[1:])
    assert any("528" in document_fragment for document_fragment in contexts[0][2])


def test_document_fragments_embeds_question_once_when_searching_amendments():
    search_repository = Mock()
    statute = Chunk(id=1, document_id=STATUTE, text="Положение", embedding=[0.1])
    amendment = Chunk(id=2, document_id=AMENDMENT, text="Поправка")
    search_repository.find_nearest_chunks.side_effect = [[statute], [amendment], []]
    search_repository.find_amendment_ids.return_value = {STATUTE: [AMENDMENT]}
    search_repository.get_document_sources.return_value = {key: Source(key, "v1", key) for key in (STATUTE, AMENDMENT)}
    search_repository.find_recent_excerpts.return_value = []
    with patch("processing.retriever.load_cross_encoder") as load_encoder:
        load_encoder.return_value.predict.return_value = [1.0]
        retriever = DocumentFragmentRetriever(search_repository, "test")
    retriever.embedder = Mock()
    retriever.embedder.embed_text.return_value = [0.2]

    document_fragments = retriever.retrieve_document_fragments("Что изменилось?")

    assert [document_fragment.chunk_id for document_fragment in document_fragments] == [1, 2]
    retriever.embedder.embed_text.assert_called_once_with("Что изменилось?")


def test_generation_evaluation_uses_both_contexts():
    class FakeProvider:
        def __init__(self):
            self.messages = []

        async def stream(self, messages):
            self.messages.append(messages[-1]["content"])
            yield "Ответ."

    class FakeJudge:
        def __init__(self):
            self.inputs = []

        def request_json(self, instruction, message, schema):
            self.inputs.append(json.loads(message))
            return {"correct": True, "faithful": True, "reason": ""}

    provider, judge = FakeProvider(), FakeJudge()
    result = {"id": "test", "question": "Вопрос", "reference": "Эталон",
              "top5": {"hit_rate": 1, "recall": 1, "precision": 0.2, "mrr": 1},
              "expanded_recall": 1, "search_ms": 1, "retrieval_ms": 2}
    asyncio.run(evaluate_generation([(result, ["Найденный фрагмент"], ["Эталонный фрагмент"])],
                                    AnswerGenerator(provider), judge, 1))

    assert "Найденный фрагмент" in provider.messages[0]
    assert "Эталонный фрагмент" in provider.messages[1]
    assert len(judge.inputs) == 2
    assert all(item["reference"] == result["reference"] for item in judge.inputs)
    summary = summarize([result], with_generation=True)
    assert summary["retrieved"]["answer_accuracy"] == 1
    assert summary["oracle"]["faithfulness"] == 1


def test_context_excludes_deleted_documents_in_both_ranked_and_recent_results():
    search_repository = Mock()
    obsolete = Chunk(id=1, document_id="removed", text="Устаревший текст")
    current = Chunk(id=2, document_id="current", text="Актуальный текст")
    search_repository.find_recent_excerpts.return_value = [Chunk(id=3, document_id="removed", text="Устаревшая выдержка")]
    search_repository.get_document_sources.return_value = {"current": Source("Положение", "v2", "Положение")}
    with patch("processing.retriever.load_cross_encoder"):
        retriever = DocumentFragmentRetriever(search_repository, "test")

    contexts = retriever.format_contexts([obsolete, current], question="Условия", excerpt_limit=1)

    assert contexts == ["Положение\nАктуальный текст"]
