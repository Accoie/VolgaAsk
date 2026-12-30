"""Сравнение методов отбора фрагментов на одной разметке, без генерации ответов."""

import argparse
import json
import sys
from dataclasses import dataclass

from configs.config import RerankerOptions
from corpus_snapshot import DATASET, SNAPSHOT, EvaluationCase, compute_checksum
from database.models import Chunk
from database.search import PostgresKnowledgeSearchRepository
from hybrid_search import BM25, BM25_B, BM25_K1, RRF_K, fuse_rankings
from postgres_corpus import open_test_database
from processing.retriever import DocumentFragmentRetriever
from retrieval_metrics import TOP_K, retrieval_metrics, summarize_method
from search_fixture import EvaluationCorpus
from sqlalchemy import select
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class SearchRankings:
    candidates: dict[str, list[Chunk]]
    methods: dict[str, list[Chunk]]


class ComparisonRetriever(DocumentFragmentRetriever):
    # Для сравнения методов фиксируем глубину выборки независимо от настроек сервиса.
    candidate_limit = 20

    def __init__(self, repository: PostgresKnowledgeSearchRepository) -> None:
        # Историческое сравнение методов оценивает все 20 полных текстов.
        super().__init__(repository, options=RerankerOptions(focused=False))

    def rank_candidates(self, question: str, lexical: BM25, *, hybrid: bool) -> SearchRankings:
        embedding = self.embedder.embed_text(question)
        vector = self.search_repository.find_nearest_chunks(embedding, self.candidate_limit)
        keywords = lexical.search(question, self.candidate_limit)
        candidates = {"vector20": vector}
        selected = vector
        if hybrid:
            selected = fuse_rankings(vector, keywords, self.candidate_limit)
            candidates.update(bm25_20=keywords, rrf20=selected)

        ranked = self.reranker.rank(question, selected, self.candidate_limit)
        candidates["reranked20"] = ranked
        first = ranked[:TOP_K]
        linked = first + self._find_amendment_chunks(question, first, TOP_K, embedding)
        if hybrid:
            methods = {"rrf": selected[:TOP_K], "rrf_reranked": first, "rrf_linked": linked}
        else:
            methods = {
                "bm25": keywords[:TOP_K],
                "vector": vector[:TOP_K],
                "reranked": first,
                "equal": ranked[: len(linked)],
                "linked": linked,
            }
        return SearchRankings(candidates, methods)


def evaluate_case(case: EvaluationCase, expected: list[Chunk], rankings: SearchRankings) -> dict:
    gold = [chunk.id for chunk in expected]
    result: dict = {"id": case["id"], "gold": gold}
    for stage, chunks in rankings.candidates.items():
        result[stage] = [chunk.id for chunk in chunks]
    for method, chunks in rankings.methods.items():
        ids = [chunk.id for chunk in chunks]
        result[method] = {"ids": ids, **retrieval_metrics(chunks, set(gold))}
    return result


def build_report(results: list[dict], lexical: BM25, methods: list[str], hybrid: bool) -> dict:
    report = {
        "count": len(results),
        "gold_pairs": sum(len(row["gold"]) for row in results),
        "sha256": {file.name: compute_checksum(file) for file in (DATASET, SNAPSHOT)},
        "bm25": {"k1": BM25_K1, "b": BM25_B, "average_length": lexical.average_length},
        "summary": {name: summarize_method(results, name) for name in methods},
        "cases": results,
    }
    if hybrid:
        report["rrf"] = {"k": RRF_K, "limit": ComparisonRetriever.candidate_limit}
    return report


def compare_methods(corpus: EvaluationCorpus, *, hybrid: bool) -> dict:
    results = []
    methods: list[str] = []
    with open_test_database() as engine:
        corpus.verify_snapshot(engine)
        with Session(engine) as db:
            lexical = BM25(list(db.scalars(select(Chunk).order_by(Chunk.id))))
        repository = PostgresKnowledgeSearchRepository(engine)
        retriever = ComparisonRetriever(repository)
        for case in corpus.cases:
            rankings = retriever.rank_candidates(case["question"], lexical, hybrid=hybrid)
            if not methods:
                methods = list(rankings.methods)
            results.append(evaluate_case(case, corpus.gold[case["id"]], rankings))
            print(case["id"], file=sys.stderr, flush=True)
    return build_report(results, lexical, methods, hybrid)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hybrid", action="store_true", help="Проверить методы с 6 по 8 с объединением по RRF")
    args = parser.parse_args()
    report = compare_methods(EvaluationCorpus.load(), hybrid=args.hybrid)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
