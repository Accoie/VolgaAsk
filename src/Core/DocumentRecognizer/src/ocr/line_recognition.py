from threading import Lock

from PIL import Image
from rapidocr.utils.output import RapidOCROutput

from ..schemas import TextBlock
from .cyrillic_engine import load_ocr_engine
from .photo import open_photo

_engine_lock = Lock()


def recognize_lines(content: bytes) -> list[TextBlock]:
    """Распознаёт строки и их положение на фотографии с учётом ориентации камеры."""
    with open_photo(content) as image:
        return recognize_image(image)


def recognize_image(image: Image.Image) -> list[TextBlock]:
    """Распознаёт фотографию или отрисованную страницу PDF."""
    with _engine_lock:
        result = load_ocr_engine()(image)
    if not isinstance(result, RapidOCROutput):
        raise ValueError("Распознавание не вернуло строки с координатами.")
    return extract_text_blocks(result)


def extract_text_blocks(result: RapidOCROutput) -> list[TextBlock]:
    if not result.txts:
        return []
    if result.boxes is None or result.scores is None:
        raise ValueError("Не получены координаты или оценки строк.")
    if not len(result.txts) == len(result.boxes) == len(result.scores):
        raise ValueError("Количество строк и результатов распознавания не совпадает.")
    return [
        TextBlock(text=text, confidence=float(score), corners=box.astype(int).tolist())
        for text, score, box in zip(result.txts, result.scores, result.boxes, strict=True)
        if text.strip()
    ]
