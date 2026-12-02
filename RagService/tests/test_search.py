import asyncio
import json

import pytest

from evaluate_rag import evaluate_generation, evaluate_retrieval, summarize
from processing.generator import Generator
from search_fixture import AMENDMENT, DATASET, STATUTE, FixtureSearch, build_retriever, load_gold


@pytest.fixture(scope="module")
def corpus():
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    store = FixtureSearch()
    gold = load_gold(store, dataset["documents"], dataset["cases"])
    return dataset, store, gold


def test_retrieval_uses_fixture_corpus(corpus):
    dataset, store, gold = corpus
    assert len(gold) == len(dataset["cases"]) == 25
    case = next(case for case in dataset["cases"] if case["id"] == "U05")
    retriever = build_retriever(store)
    results, contexts = evaluate_retrieval(retriever, [case], gold, AMENDMENT, with_generation=True)
    assert results[0]["top5"]["hit_rate"]
    assert results[0]["amendment_hit_expanded"]
    assert results[0]["expanded_recall"] >= results[0]["top5"]["recall"]
    statute_chunk = next(chunk for chunk in gold["U05"] if chunk.document_id == STATUTE)
    expanded = retriever.expand(case["question"], [statute_chunk], 5)
    assert any(chunk.document_id == AMENDMENT for chunk in expanded[1:])
    assert any("528" in passage for passage in contexts[0][2])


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
                                    Generator(provider), judge, 1))

    assert "Найденный фрагмент" in provider.messages[0]
    assert "Эталонный фрагмент" in provider.messages[1]
    assert all(item["reference"] == result["reference"] for item in judge.inputs)
    summary = summarize([result], with_generation=True)
    assert summary["retrieved"]["answer_accuracy"] == 1
    assert summary["oracle"]["faithfulness"] == 1
