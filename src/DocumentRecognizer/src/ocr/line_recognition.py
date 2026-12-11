from threading import Lock

from ..schemas import TextBlock
from .cyrillic_engine import load_engine
from .photo import open_photo

_engine_lock = Lock()


def recognize_lines(content: bytes) -> list[TextBlock]:
    """Распознаёт строки и их положение на фотографии с учётом ориентации камеры."""
    with _engine_lock:
        image = open_photo(content)
        result = load_engine()(image)
    if not result.txts:
        return []
    return [
        TextBlock(text=text, confidence=float(score), corners=box.astype(int).tolist())
        for text, score, box in zip(result.txts, result.scores, result.boxes, strict=True)
        if text.strip()
    ]
