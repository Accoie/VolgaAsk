from dataclasses import replace
from io import BytesIO
from unittest.mock import Mock

import numpy as np
import pytest
from document_recognizer.ocr import cyrillic_engine, photo
from document_recognizer.ocr.line_recognition import extract_text_blocks
from PIL import Image
from rapidocr.ch_ppocr_rec.typings import TextRecOutput
from rapidocr.utils.output import RapidOCROutput


@pytest.mark.parametrize("file_format", ["JPEG", "PNG"])
def test_accepts_photo(file_format):
    # Arrange
    content = BytesIO()
    Image.new("RGB", (40, 20)).save(content, format=file_format)

    # Act
    image = photo.open_photo(content.getvalue())

    # Assert
    assert image.size == (40, 20)


@pytest.mark.parametrize("content", [b"", b"not a photo", b"%PDF-1.7"])
def test_rejects_invalid_image(content):
    # Act & Assert
    with pytest.raises(ValueError, match="JPEG"):
        photo.open_photo(content)


def test_checks_pixel_limit_before_ocr(monkeypatch):
    # Arrange
    monkeypatch.setattr(photo, "MAX_IMAGE_PIXELS", 10)
    content = BytesIO()
    Image.new("RGB", (4, 4)).save(content, format="PNG")

    # Act & Assert
    with pytest.raises(ValueError, match="Разрешение"):
        photo.open_photo(content.getvalue())


def test_rechecks_only_uncertain_lines_in_opposite_orientation(monkeypatch):
    # Arrange
    clear, uncertain = np.zeros((2, 3)), np.arange(6).reshape(2, 3)
    first = TextRecOutput(scores=[0.98, 0.72])
    first = replace(first, txts=("Заявление", "неразборчиво"))
    retry = Mock(txts=("Прошу выдать справку",), scores=(0.99,))
    read = Mock(side_effect=[first, retry])
    monkeypatch.setattr(cyrillic_engine.RapidOCR, "recognize_txt", read)

    # Act
    result = cyrillic_engine.DocumentOCR().recognize_txt([clear, uncertain])

    # Assert
    (retried_lines,) = read.call_args.args
    assert len(retried_lines) == 1
    np.testing.assert_array_equal(retried_lines[0], np.rot90(uncertain, 2))
    assert result.txts == ("Заявление", "Прошу выдать справку")
    assert result.scores == [0.98, 0.99]
    assert first.scores == [0.98, 0.72]


@pytest.mark.parametrize("original_score, alternate_score", [(0.70, 0.82), (0.89, 0.91)])
def test_keeps_original_reading_when_rotation_is_inconclusive(monkeypatch, original_score, alternate_score):
    # Arrange
    line = np.zeros((2, 3))
    first = TextRecOutput(txts=("Справка",), scores=[original_score])
    retry = Mock(txts=("Ошибка",), scores=(alternate_score,))
    monkeypatch.setattr(cyrillic_engine.RapidOCR, "recognize_txt", Mock(side_effect=[first, retry]))

    # Act
    result = cyrillic_engine.DocumentOCR().recognize_txt([line])

    # Assert
    assert result.txts == ("Справка",)
    assert result.scores == [original_score]


def test_empty_ocr_output_has_no_lines():
    assert extract_text_blocks(RapidOCROutput()) == []


@pytest.mark.parametrize("scores, boxes", [(None, np.zeros((1, 4, 2))), ((0.8,), None), ((0.8,), np.empty((0, 4, 2)))])
def test_incomplete_ocr_output_cannot_be_used_as_evidence(scores, boxes):
    result = RapidOCROutput(txts=("Заявление",), scores=scores, boxes=boxes)
    with pytest.raises(ValueError):
        extract_text_blocks(result)


def test_incomplete_scores_are_rejected_before_rotation(monkeypatch):
    first = Mock(txts=("Заявление",), scores=(0.6, 0.7))
    read = Mock(return_value=first)
    monkeypatch.setattr(cyrillic_engine.RapidOCR, "recognize_txt", read)

    with pytest.raises(ValueError, match="оценка распознавания"):
        cyrillic_engine.DocumentOCR().recognize_txt([np.zeros((2, 3))])
    read.assert_called_once()


@pytest.mark.parametrize("retry", [
    TextRecOutput(txts=None, scores=[]),
    TextRecOutput(txts=("Другая строка",), scores=[]),
    TextRecOutput(txts=("  ",), scores=[0.99]),
])
def test_unusable_retry_preserves_original_line(monkeypatch, retry):
    original = TextRecOutput(txts=("Справка",), scores=[0.6])
    read = Mock(side_effect=[original, retry])
    monkeypatch.setattr(cyrillic_engine.RapidOCR, "recognize_txt", read)

    result = cyrillic_engine.DocumentOCR().recognize_txt([np.zeros((2, 3))])

    assert result.txts == original.txts
    assert result.scores == original.scores


def test_reliable_lines_are_read_once(monkeypatch):
    original = TextRecOutput(txts=("Справка",), scores=[cyrillic_engine.RELIABLE_LINE_SCORE])
    read = Mock(return_value=original)
    monkeypatch.setattr(cyrillic_engine.RapidOCR, "recognize_txt", read)

    result = cyrillic_engine.DocumentOCR().recognize_txt([np.zeros((2, 3))])

    assert result is original
    read.assert_called_once()
