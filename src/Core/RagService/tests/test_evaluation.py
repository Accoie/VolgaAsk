import asyncio
import json
import os
from unittest.mock import Mock

import pytest
from corpus_snapshot import AMENDMENT, STATUTE, EvaluationCase, read_dataset
from database.models import Chunk
from evaluate_rag import evaluate_generation, evaluate_retrieval
from processing.generator import AnswerGenerator
from retrieval_metrics import retrieval_metrics, summarize, summarize_generation
from search_fixture import EvaluationCorpus, build_retriever, load_gold


def test_evaluation_covers_all_documents_with_unique_grounded_questions():
    corpus = EvaluationCorpus.load()
    cases = corpus.cases
    assert len(cases) == 80
    assert len({case["question"].strip().casefold() for case in cases}) == len(cases)
    assert all(case["reference"].strip() and case["question"].strip() for case in cases)
    documents = set(read_dataset()["documents"].values())
    assert {chunk.document_id for chunk in corpus.repository.chunks} == documents
    covered = {chunk.document_id for group in corpus.gold.values() for chunk in group}
    assert covered == documents


@pytest.mark.skipif(not os.getenv("EMBEDDINGS_URL"), reason="Set EMBEDDINGS_URL for corpus retrieval")
def test_statute_search_includes_relevant_amendment():
    corpus = EvaluationCorpus.load(["U05"])
    retriever = build_retriever(corpus.repository)
    results, contexts = evaluate_retrieval(retriever, corpus, with_generation=True)

    assert results[0]["top5"]["hit_rate"]
    assert results[0]["amendment_hit_expanded"]
    assert results[0]["expanded_recall"] >= results[0]["top5"]["recall"]
    statute = next(chunk for chunk in corpus.gold["U05"] if chunk.document_id == STATUTE)
    expanded = retriever.expand(corpus.cases[0]["question"], [statute], 5)
    assert any(chunk.document_id == AMENDMENT for chunk in expanded[1:])
    assert any("528" in fragment for fragment in contexts[0][2])


def test_duplicate_hit_does_not_cover_a_second_required_fragment():
    found = [Chunk(id=9), Chunk(id=1), Chunk(id=1)]
    metrics = retrieval_metrics(found, {1, 2})
    assert metrics == {"hit_rate": 1, "recall": 0.5, "precision": 1 / 3, "mrr": 0.5}


@pytest.mark.parametrize("sources", [[], [("A", 0, [2])], [("A", 0, [1])] * 2])
def test_invalid_references_are_rejected_before_scoring(sources):
    chunk = Chunk(id=1, page_numbers=[1])
    repository = Mock(by_index={("file.pdf", 0): chunk})
    case: EvaluationCase = {"id": "Q1", "question": "Вопрос", "reference": "Ответ", "sources": sources}

    with pytest.raises(ValueError, match="Q1"):
        load_gold(repository, {"A": "file.pdf"}, [case])


def test_empty_search_counts_as_a_miss():
    assert retrieval_metrics([], {1}) == {"hit_rate": 0, "recall": 0, "precision": 0, "mrr": 0}


def test_judge_errors_do_not_count_as_incorrect_answers():
    summary = summarize_generation([{"correct": True, "faithful": False}, {"error": "timeout"}])
    assert summary["scored"] == summary["errors"] == 1
    assert summary["answer_accuracy"] == 1
    assert summary["faithfulness"] == 0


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


def test_generation_evaluation_uses_both_contexts():
    provider = FakeProvider()
    judge = FakeJudge()
    result: dict = {"id": "test", "question": "Вопрос", "reference": "Эталон"}
    inputs = [(result, ["Найденный фрагмент"], ["Эталонный фрагмент"])]

    asyncio.run(evaluate_generation(inputs, AnswerGenerator(provider), judge, 1))

    assert "Найденный фрагмент" in provider.messages[0]
    assert "Эталонный фрагмент" in provider.messages[1]
    assert len(judge.inputs) == 2
    assert all(item["reference"] == result["reference"] for item in judge.inputs)
    assert result["retrieved"]["correct"]
    assert result["oracle"]["faithful"]


def test_latency_percentile_uses_nearest_rank_for_each_stage():
    rows = [
        {
            "top5": retrieval_metrics([], {1}),
            "expanded_recall": 0,
            "search_ms": elapsed,
            "retrieval_ms": elapsed * 2,
        }
        for elapsed in range(20, 0, -1)
    ]
    summary = summarize(rows)
    assert summary["search_ms_p95"] == 19
    assert summary["retrieval_ms_p95"] == 38
    assert summary["search_ms_mean"] == 10.5
