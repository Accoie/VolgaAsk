from dataclasses import replace
from functools import cache

import numpy as np
from pydantic import FilePath, PositiveInt
from pydantic_settings import SettingsConfigDict
from rapidocr import RapidOCR
from volgaask_settings import EnvironmentOptions

CYRILLIC_LINE_HEIGHT = 48
CYRILLIC_MIN_WIDTH = 640
CYRILLIC_WIDTH_FACTOR = 2.0
RELIABLE_LINE_SCORE = 0.90
MIN_ROTATION_GAIN = 0.05


class OcrOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="OCR_", frozen=True)

    model_path: FilePath
    threads: PositiveInt = 4
    batch_size: PositiveInt = 2


@cache
def load_ocr_engine():
    """Подключает локальные веса для печатной и рукописной кириллицы."""
    options = OcrOptions.from_environment()
    engine = DocumentOCR(params={
        "Rec.model_path": str(options.model_path),
        "Rec.rec_batch_num": options.batch_size,
        "Rec.rec_img_shape": [3, CYRILLIC_LINE_HEIGHT, CYRILLIC_LINE_HEIGHT],
        "EngineConfig.onnxruntime.intra_op_num_threads": options.threads,
    })

    recognizer = engine._load_rec_model()
    resize = recognizer.resize_norm_img
    min_ratio = CYRILLIC_MIN_WIDTH / CYRILLIC_LINE_HEIGHT

    def resize_cyrillic_line(img: np.ndarray, max_wh_ratio: float) -> np.ndarray:
        return resize(img, max(min_ratio, CYRILLIC_WIDTH_FACTOR * max_wh_ratio))

    recognizer.resize_norm_img = resize_cyrillic_line
    return engine


class DocumentOCR(RapidOCR):
    def recognize_txt(self, img):
        """Перепроверяет ориентацию сомнительных строк до фильтрации результатов RapidOCR."""
        read = super().recognize_txt
        result = read(img)
        if not result.txts:
            return result
        if len(result.txts) != len(img) or len(result.scores) != len(img):
            raise ValueError("Для каждой строки нужны текст и оценка распознавания.")
        uncertain_line_indices = [i for i, score in enumerate(result.scores) if score < RELIABLE_LINE_SCORE]
        if not uncertain_line_indices:
            return result

        rotated = [img[line_index][::-1, ::-1].copy() for line_index in uncertain_line_indices]
        alternate = read(rotated)
        if not alternate.txts or len(alternate.txts) != len(uncertain_line_indices):
            return result
        if len(alternate.scores) != len(alternate.txts):
            return result

        texts, scores = list(result.txts), list(result.scores)
        for line_index, text, score in zip(uncertain_line_indices, alternate.txts, alternate.scores, strict=True):
            more_reliable = score >= RELIABLE_LINE_SCORE and score - scores[line_index] >= MIN_ROTATION_GAIN
            if text.strip() and more_reliable:
                texts[line_index], scores[line_index] = text, score
        return replace(result, txts=tuple(texts), scores=scores)
