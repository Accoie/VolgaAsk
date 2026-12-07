import os
from functools import cache
from io import BytesIO
from threading import Lock

from PIL import Image, ImageOps, UnidentifiedImageError
from rapidocr import RapidOCR

from .schemas import TextBlock

MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_IMAGE_PIXELS = 24_000_000
CYRILLIC_LINE_HEIGHT = 48
CYRILLIC_MIN_WIDTH = 640
CYRILLIC_WIDTH_FACTOR = 2.0
RELIABLE_LINE_SCORE = 0.90
MIN_ROTATION_GAIN = 0.05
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


def open_photo(content: bytes) -> Image.Image:
    """Проверяет формат и разрешение до декодирования изображения."""
    try:
        with Image.open(BytesIO(content), formats=("JPEG", "PNG")) as photo:
            if photo.width * photo.height > MAX_IMAGE_PIXELS:
                raise ValueError("Разрешение фотографии превышает 24 мегапикселя.")
            return ImageOps.exif_transpose(photo).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Не удалось прочитать фотографию. Выберите исправный JPEG или PNG.") from error


@cache
def load_engine():
    """Подключает локальные веса для печатной и рукописной кириллицы."""
    engine = DocumentOCR(params={
        "Rec.model_path": os.environ["OCR_MODEL_PATH"],
        "Rec.rec_img_shape": [3, CYRILLIC_LINE_HEIGHT, CYRILLIC_LINE_HEIGHT],
        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
    })
    # RapidOCR 3.10 загружает модель лениво. Кириллическим весам нужен правый отступ
    # по ширине самой длинной строки в пакете (см. пример авторов модели в README).
    recognizer = engine._load_rec_model()
    resize = recognizer.resize_norm_img
    min_ratio = CYRILLIC_MIN_WIDTH / CYRILLIC_LINE_HEIGHT

    def resize_cyrillic_line(image, batch_ratio):
        return resize(image, max(min_ratio, CYRILLIC_WIDTH_FACTOR * batch_ratio))

    recognizer.resize_norm_img = resize_cyrillic_line
    return engine


class DocumentOCR(RapidOCR):
    def recognize_txt(self, img):
        """Перепроверяет ориентацию сомнительных строк до фильтрации результатов RapidOCR."""
        read = super().recognize_txt
        result = read(img)
        uncertain = [i for i, score in enumerate(result.scores) if score < RELIABLE_LINE_SCORE]
        if not uncertain:
            return result

        rotated = [img[i][::-1, ::-1].copy() for i in uncertain]
        alternate = read(rotated)
        texts, scores = list(result.txts), list(result.scores)
        for i, text, score in zip(uncertain, alternate.txts, alternate.scores, strict=True):
            more_reliable = score >= RELIABLE_LINE_SCORE and score - scores[i] >= MIN_ROTATION_GAIN
            if text.strip() and more_reliable:
                texts[i], scores[i] = text, score
        result.txts, result.scores = tuple(texts), scores
        return result
