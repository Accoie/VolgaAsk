"""Измерение поискового этапа чата на отдельном снимке PostgreSQL."""

import json
import sys
from time import perf_counter

from configs.config import ModelsConfig
from corpus_snapshot import EvaluationCase
from database.models import Chunk
from database.search import PostgresKnowledgeSearchRepository
from postgres_corpus import open_test_database
from processing.retriever import DocumentFragmentRetriever
from retrieval_metrics import TOP_K, score_search_stages, summarize
from search_fixture import EvaluationCorpus


class MeasuredRetriever(DocumentFragmentRetriever):
    """Фиксирует границы этапов, сохраняя алгоритм поиска сервиса."""

    def _search_by_vector(self, question, vector, limit):
        self.ranked = super()._search_by_vector(question, vector, limit)
        self.ranked_at = perf_counter()
        return self.ranked

    def _build_document_fragments(self, chunks, question, excerpt_limit):
        self.expanded = list(chunks)
        return super()._build_document_fragments(chunks, question, excerpt_limit)


def measure(retriever: MeasuredRetriever, case: EvaluationCase, expected: list[Chunk]) -> dict:
    gold = {chunk.id for chunk in expected}
    started = perf_counter()
    fragments = retriever.retrieve_document_fragments(case["question"], TOP_K)
    ended = perf_counter()
    expanded = retriever.expanded
    ids = [fragment.chunk_id for fragment in fragments]
    if ids[: len(expanded)] != [chunk.id for chunk in expanded]:
        raise ValueError("Нарушена последовательность источников в контексте.")
    return {
        "id": case["id"],
        **score_search_stages(retriever.ranked, expanded, gold),
        "excerpt_ids": ids[len(expanded) :],
        "context_id_recall": len(gold.intersection(ids)) / len(gold),
        "search_ms": round((retriever.ranked_at - started) * 1000, 1),
        "retrieval_ms": round((ended - started) * 1000, 1),
    }


def main() -> None:
    corpus = EvaluationCorpus.load()
    results = []
    with open_test_database() as engine:
        corpus.verify_snapshot(engine)
        repository = PostgresKnowledgeSearchRepository(engine)
        retriever = MeasuredRetriever(repository, ModelsConfig.RERANKER)
        for case in corpus.cases:
            result = measure(retriever, case, corpus.gold[case["id"]])
            results.append(result)
            print(result["id"], result["retrieval_ms"], file=sys.stderr)
    print(json.dumps({"count": len(results), "summary": summarize(results), "cases": results}))


if __name__ == "__main__":
    main()
