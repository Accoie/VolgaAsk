from io import BytesIO
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image

from document_recognizer.ocr import cyrillic_engine, photo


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
    first = Mock(txts=("Заявление", "неразборчиво"), scores=(0.98, 0.72))
    retry = Mock(txts=("Прошу выдать справку",), scores=(0.99,))
    read = Mock(side_effect=[first, retry])
    monkeypatch.setattr(cyrillic_engine.RapidOCR, "recognize_txt", read)

    # Act
    result = cyrillic_engine.DocumentOCR().recognize_txt([clear, uncertain])

    # Assert
    retried_lines, = read.call_args.args
    assert len(retried_lines) == 1
    np.testing.assert_array_equal(retried_lines[0], np.rot90(uncertain, 2))
    assert result.txts == ("Заявление", "Прошу выдать справку")
    assert result.scores == [0.98, 0.99]


@pytest.mark.parametrize("original_score, alternate_score", [(0.70, 0.82), (0.89, 0.91)])
def test_keeps_original_reading_when_rotation_is_inconclusive(monkeypatch, original_score, alternate_score):
    # Arrange
    line = np.zeros((2, 3))
    first = Mock(txts=("Справка",), scores=(original_score,))
    retry = Mock(txts=("Ошибка",), scores=(alternate_score,))
    monkeypatch.setattr(cyrillic_engine.RapidOCR, "recognize_txt", Mock(side_effect=[first, retry]))

    # Act
    result = cyrillic_engine.DocumentOCR().recognize_txt([line])

    # Assert
    assert result.txts == ("Справка",)
    assert result.scores == [original_score]
