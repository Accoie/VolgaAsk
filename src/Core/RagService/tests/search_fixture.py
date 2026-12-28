from dataclasses import dataclass
from itertools import islice

import numpy as np
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from configs.config import ModelsConfig
from corpus_snapshot import AMENDMENT, STATUTE, EvaluationCase, read_dataset, read_snapshot
from database.knowledge_models import KnowledgeDocument
from database.models import Chunk
from database.search import Source
from processing.retriever import DocumentFragmentRetriever


class FixtureSearch:
    """Хранилище тестового корпуса в памяти."""

    def __init__(self) -> None:
        snapshot = read_snapshot()
        self.filenames = {document["sha256"]: name for name, document in snapshot.items()}
        self.chunks = [
            Chunk(document_id=filename, **row)
            for filename, document in snapshot.items()
            for row in document["chunks"]
        ]
        for index, chunk in enumerate(self.chunks, 1):
            chunk.id = index
        self.by_index = {(chunk.document_id, chunk.chunk_index): chunk for chunk in self.chunks}
        vectors = np.array([chunk.embedding for chunk in self.chunks], dtype=np.float32)
        self.vectors = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    def find_nearest_chunks(self, query_embedding, limit, documents=None):
        query = np.asarray(query_embedding, dtype=np.float32)
        scores = self.vectors @ query
        ranked = np.argsort(-scores, kind="stable")
        allowed = set(documents) if documents is not None else None
        if allowed is None:
            return [self.chunks[index] for index in ranked[:limit]]
        matches = (self.chunks[index] for index in ranked)
        eligible = (chunk for chunk in matches if chunk.document_id in allowed)
        return list(islice(eligible, limit))

    def find_amendment_ids(self, document_ids):
        return {STATUTE: [AMENDMENT]} if STATUTE in document_ids else {}

    def get_document_sources(self, ids):
        label = "Приказ № 528 от 2022-06-02. Изменяет устав ПГТУ."
        return {key: Source(key, "fixture", label if key == AMENDMENT else key) for key in ids}

    def find_recent_excerpts(self, question, found, limit):
        return []


def build_retriever(search_repository):
    return DocumentFragmentRetriever(search_repository, ModelsConfig.RERANKER)



@dataclass
class EvaluationCorpus:
    cases: list[EvaluationCase]
    repository: FixtureSearch
    gold: dict[str, list[Chunk]]

    @classmethod
    def load(cls, case_ids: list[str] | None = None) -> "EvaluationCorpus":
        dataset = read_dataset()
        cases = [case for case in dataset["cases"] if not case_ids or case["id"] in case_ids]
        if not cases:
            raise ValueError("Для эксперимента нужен хотя бы один вопрос.")
        repository = FixtureSearch()
        gold = load_gold(repository, dataset["documents"], cases)
        return cls(cases, repository, gold)

    def verify_snapshot(self, engine: Engine) -> None:
        with Session(engine) as db:
            documents = {
                str(doc.id): self.repository.filenames.get(doc.checksum)
                for doc in db.scalars(select(KnowledgeDocument))
            }
            rows = db.execute(select(Chunk.id, Chunk.document_id, Chunk.chunk_index).order_by(Chunk.id))
            actual = [(row.id, documents.get(row.document_id), row.chunk_index) for row in rows]
        expected = [(chunk.id, chunk.document_id, chunk.chunk_index) for chunk in self.repository.chunks]
        if actual != expected:
            raise ValueError("Идентификаторы фрагментов не соответствуют снимку.")


def load_gold(
    search_repository: FixtureSearch, documents: dict[str, str], cases: list[EvaluationCase],
) -> dict[str, list[Chunk]]:
    """Проверяет разметку по страницам локального корпуса."""
    gold = {}
    for case in cases:
        selected = []
        for source, index, pages in case["sources"]:
            filename = documents[source]
            chunk = search_repository.by_index.get((filename, index))
            if chunk is None or not pages or not set(pages).issubset(chunk.page_numbers):
                raise ValueError(f"{case['id']}: проверь разметку {filename}, чанк {index}, страницы {pages}")
            selected.append(chunk)
        if not selected or len({chunk.id for chunk in selected}) != len(selected):
            raise ValueError(f"{case['id']}: отсутствуют или повторяются эталонные фрагменты.")
        if case["id"] in gold:
            raise ValueError(f"Повторный идентификатор вопроса {case['id']}")
        gold[case["id"]] = selected
    return gold
