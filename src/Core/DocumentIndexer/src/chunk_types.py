from typing import TypedDict


class DocumentChunk(TypedDict):
    text: str
    chunk_index: int
    headings: list[str]
    page_numbers: list[int]


class EmbeddedDocumentChunk(DocumentChunk):
    embedding: list[float]
