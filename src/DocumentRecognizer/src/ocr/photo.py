from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_IMAGE_PIXELS = 24_000_000


def open_photo(content: bytes) -> Image.Image:
    """Проверяет формат и разрешение до декодирования изображения."""
    try:
        with Image.open(BytesIO(content), formats=("JPEG", "PNG")) as photo:
            if photo.width * photo.height > MAX_IMAGE_PIXELS:
                raise ValueError("Разрешение фотографии превышает 24 мегапикселя.")
            return ImageOps.exif_transpose(photo).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Не удалось прочитать фотографию. Выберите исправный JPEG или PNG.") from error
