"""Извлечение ссылок на фрагменты из потока ответа."""
import re

from .retriever import Passage


CITATION = re.compile(r"\[\[(\d{1,6})\]\]")


def extract_citations(word: str, passages: list[Passage], cited: dict[int, Passage]) -> str:
    """Извлекает метки из целых слов потока, игнорируя неизвестные номера."""
    for match in CITATION.finditer(word):
        number = int(match[1])
        if 1 <= number <= len(passages):
            cited[number] = passages[number - 1]
    return CITATION.sub("", word)


def reference(passage: Passage) -> dict:
    """Сохраняет происхождение цитаты без полного текста фрагмента."""
    return dict(documentId=passage.document_id, chunkId=passage.chunk_id, pages=passage.pages,
                title=passage.title, version=passage.version)


