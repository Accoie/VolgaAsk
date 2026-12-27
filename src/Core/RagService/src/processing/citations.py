"""Извлечение ссылок на фрагменты из потока ответа."""
import re

from .retriever import DocumentFragment


CITATION = re.compile(r"\[\[(\d{1,6})\]\]")


def extract_citations(
    word: str,
    document_fragments: list[DocumentFragment],
    cited: dict[int, DocumentFragment],
) -> str:
    """Извлекает метки из целых слов потока, игнорируя неизвестные номера."""
    for match in CITATION.finditer(word):
        number = int(match[1])
        if 1 <= number <= len(document_fragments):
            cited[number] = document_fragments[number - 1]
    return CITATION.sub("", word)


def reference(document_fragment: DocumentFragment) -> dict:
    """Сохраняет происхождение цитаты без полного текста фрагмента."""
    return dict(
        documentId=document_fragment.document_id,
        chunkId=document_fragment.chunk_id,
        pages=document_fragment.pages,
        title=document_fragment.title,
        version=document_fragment.version,
    )
