"""Файлы тестового корпуса, общие для DocumentIndexer и RagService."""

import gzip
import hashlib
import json
from functools import cache
from pathlib import Path
from typing import TypedDict

DATA = Path(__file__).parent / "data"
DATASET = DATA / "rag_eval.json"
SNAPSHOT = DATA / "search_corpus.json.gz"


class EvaluationCase(TypedDict):
    id: str
    question: str
    reference: str
    sources: list[tuple[str, int, list[int]]]


class Dataset(TypedDict):
    documents: dict[str, str]
    cases: list[EvaluationCase]


class SnapshotDocument(TypedDict):
    sha256: str
    chunks: list[dict]


@cache
def read_dataset() -> Dataset:
    return json.loads(DATASET.read_text(encoding="utf-8"))


def compute_checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_snapshot() -> dict[str, SnapshotDocument]:
    with gzip.open(SNAPSHOT, "rt", encoding="utf-8") as file:
        documents = json.load(file)
    for filename, document in documents.items():
        if compute_checksum(DATA / "documents" / filename) != document["sha256"]:
            raise ValueError(f"Контрольная сумма не совпадает: {filename}")
    return documents


# Связь между документами разметки, одинаковая в памяти и в PostgreSQL.
_documents = read_dataset()["documents"]
STATUTE = _documents["U"]
AMENDMENT = _documents["L"]
