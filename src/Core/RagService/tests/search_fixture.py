import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

from configs.config import ModelsConfig
from database.models import Chunk
from database.search import Source
from processing.retriever import DocumentFragmentRetriever

DATA = Path(__file__).parent / "data"
DATASET = DATA / "rag_eval.json"
STATUTE = "190125-ustav.pdf"
AMENDMENT = "pril_ustav_2022.pdf"


class FixtureSearch:
    """Хранилище тестового корпуса в памяти."""

    def __init__(self):
        with gzip.open(DATA / "search_corpus.json.gz", "rt", encoding="utf-8") as file:
            corpus = json.load(file)
        self.chunks = []
        for filename, document in corpus.items():
            pdf = DATA / "documents" / filename
            with pdf.open("rb") as file:
                digest = hashlib.file_digest(file, "sha256").hexdigest()
            if digest != document["sha256"]:
                raise ValueError(f"Фикстура чанков не соответствует PDF {filename}")
            self.chunks.extend(Chunk(document_id=filename, **row) for row in document["chunks"])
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
        return [self.chunks[i] for i in ranked if allowed is None or self.chunks[i].document_id in allowed][:limit]

    def find_amendment_ids(self, document_ids):
        return {STATUTE: [AMENDMENT]} if STATUTE in document_ids else {}

    def get_document_sources(self, ids):
        label = "Приказ № 528 от 2022-06-02. Изменяет устав ПГТУ."
        return {key: Source(key, "fixture", label if key == AMENDMENT else key) for key in ids}

    def find_recent_excerpts(self, question, found, limit):
        return []


def build_retriever(search_repository):
    return DocumentFragmentRetriever(search_repository, ModelsConfig.RERANKER)


def load_gold(search_repository, documents, cases):
    """Проверяет разметку по страницам локального корпуса."""
    gold = {}
    for case in cases:
        selected = []
        for source, index, pages in case["sources"]:
            filename = documents[source]
            chunk = search_repository.by_index.get((filename, index))
            if chunk is None or not set(pages).issubset(chunk.page_numbers):
                raise ValueError(f"{case['id']}: проверь разметку {filename}, чанк {index}, страницы {pages}")
            selected.append(chunk)
        gold[case["id"]] = selected
    return gold
