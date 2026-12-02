import re
from io import BytesIO
from pathlib import Path

from docx import Document
from llm.base import BaseLLMProvider
from llm.volgatech import VolgatechProvider

from .document_utils import clean_copy, load_document, text_nodes
from .links import TemporaryLinks
from .prompts import ANONYMIZATION_PROMPT

MAX_BATCH_CHARS = 5_000
MAX_BATCH_PARAGRAPHS = 32

PAIR = {
    "type": "object",
    "properties": {
        "paragraph_index": {"type": "integer"},
        "original": {"type": "string"},
        "replacement": {"type": "string"},
    },
    "required": ["paragraph_index", "original", "replacement"],
    "additionalProperties": False,
}
SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": PAIR}},
    "required": ["items"],
    "additionalProperties": False,
}


def replacements(model: BaseLLMProvider, paragraphs: list[str]) -> list[dict[str, str]]:
    """Запрашивает и проверяет замены для группы абзацев."""
    if not any(text.strip() for text in paragraphs):
        return [{} for _ in paragraphs]
    data = [{"paragraph_index": index, "text": text} for index, text in enumerate(paragraphs)]
    result = model.request_json(ANONYMIZATION_PROMPT, data, SCHEMA)
    try:
        return validate_replacements(result["items"], paragraphs)
    except (ValueError, TypeError, KeyError):
        raise ValueError("Модель вернула некорректный набор замен.") from None


def validate_replacements(items: list, paragraphs: list[str]) -> list[dict[str, str]]:
    """Проверяет, что каждая замена однозначно относится к указанному абзацу."""
    if not isinstance(items, list):
        raise ValueError
    mappings: list[dict[str, str]] = [{} for _ in paragraphs]
    for item in items:
        index, original, replacement = item["paragraph_index"], item["original"], item["replacement"]
        if type(index) is not int or not 0 <= index < len(paragraphs):
            raise ValueError
        if not isinstance(original, str) or not original.strip():
            raise ValueError
        if not isinstance(replacement, str) or not replacement.strip() or original.casefold() == replacement.casefold():
            raise ValueError
        text = paragraphs[index]
        start = text.find(original)
        if start < 0 or start != text.rfind(original):
            raise ValueError
        if mappings[index].setdefault(original, replacement) != replacement:
            raise ValueError
    return mappings


def batches(texts: list[str]):
    """Делит текст по границам абзацев."""
    batch, size = [], 0
    for text in texts:
        if len(text) > MAX_BATCH_CHARS:
            raise ValueError("Абзац превышает размер контекста обезличивания.")
        if size + len(text) > MAX_BATCH_CHARS or len(batch) >= MAX_BATCH_PARAGRAPHS:
            yield batch
            batch, size = [], 0
        batch.append(text)
        size += len(text)
    if batch:
        yield batch


def replace_paragraph(nodes: list, pattern: re.Pattern, values: dict) -> None:
    """Заменяет фрагменты, в том числе разбитые на стили."""
    text = "".join(node.text or "" for node in nodes)
    matches = list(pattern.finditer(text))
    if len(matches) != len(values):
        raise ValueError("Модель предложила пересекающиеся замены.")
    offsets = []
    start = 0
    for node in nodes:
        end = start + len(node.text or "")
        offsets.append((node, start, end))
        start = end
    for match in reversed(matches):
        for node, start, end in offsets:
            if end <= match.start() or start >= match.end():
                continue
            insert = values[match.group()] if start <= match.start() else ""
            content = node.text or ""
            node.text = content[:max(0, match.start() - start)] + insert + content[match.end() - start:]


def anonymize(stream: BytesIO, model: BaseLLMProvider) -> bytes:
    """Возвращает обезличенную текстовую копию DOCX."""
    document, roots = clean_copy(Document(stream))
    paragraphs = [text_nodes(p) for root in roots for p in root.xpath(".//w:p")]
    texts = ["".join(node.text or "" for node in nodes) for nodes in paragraphs]
    if not any(text.strip() for text in texts):
        raise ValueError("В документе нет доступного текста.")
    mappings = (values for batch in batches(texts) for values in replacements(model, batch))
    for nodes, values in zip(paragraphs, mappings, strict=True):
        if values:
            pattern = re.compile("|".join(re.escape(key) for key in sorted(values, key=len, reverse=True)))
            replace_paragraph(nodes, pattern, values)
    result = BytesIO()
    document.save(result)
    return result.getvalue()


class DocumentAnonymizer:
    def __init__(self, ttl_seconds: int = 300):
        """Настраивает модель и срок хранения копий."""
        self.model = VolgatechProvider.for_documents()
        self.links = TemporaryLinks(ttl_seconds)

    def anonymize(self, source: str | Path) -> str:
        """Принимает ссылку на DOCX и возвращает ссылку на копию."""
        with load_document(source) as stream:
            data = anonymize(stream, self.model)
        return self.links.publish(data)

    def close(self) -> None:
        """Закрывает все ссылки сервиса."""
        self.links.close()

    def __enter__(self):
        """Возвращает запущенный сервис."""
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        """Освобождает ресурсы сервиса."""
        self.close()
