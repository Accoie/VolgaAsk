from dataclasses import replace
from functools import cache

import numpy as np
from pydantic import FilePath, PositiveInt
from pydantic_settings import SettingsConfigDict
from rapidocr import RapidOCR
from rapidocr.ch_ppocr_rec.typings import TextRecOutput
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
    def recognize_txt(self, img: list[np.ndarray]) -> TextRecOutput:
        """Повторно распознаёт только строки с низкой уверенностью."""
        original = super().recognize_txt(img)
        indices = uncertain_line_indices(original, len(img))
        if not indices:
            return original

        rotated = [np.rot90(img[index], 2).copy() for index in indices]
        alternative = super().recognize_txt(rotated)
        return merge_rotated_lines(original, indices, alternative)


def uncertain_line_indices(result: TextRecOutput, line_count: int) -> list[int]:
    if not result.txts:
        return []
    if not has_complete_readings(result, line_count):
        raise ValueError("Для каждой строки нужны текст и оценка распознавания.")
    return [index for index, score in enumerate(result.scores) if score < RELIABLE_LINE_SCORE]


def has_complete_readings(result: TextRecOutput, line_count: int) -> bool:
    return len(result.txts or ()) == len(result.scores) == line_count


def merge_rotated_lines(original: TextRecOutput, indices: list[int], alternative: TextRecOutput) -> TextRecOutput:
    """Сохраняет исходные строки при неполном или неубедительном повторном чтении."""
    if not has_complete_readings(alternative, len(indices)):
        return original

    texts = list(original.txts or ())
    scores = original.scores.copy()
    for index, text, score in zip(indices, alternative.txts or (), alternative.scores, strict=True):
        if text.strip() and is_more_reliable(scores[index], score):
            texts[index] = text
            scores[index] = score
    return replace(original, txts=tuple(texts), scores=scores)


def is_more_reliable(original_score: float, rotated_score: float) -> bool:
    return rotated_score >= RELIABLE_LINE_SCORE and rotated_score - original_score >= MIN_ROTATION_GAIN
