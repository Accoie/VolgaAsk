from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname, urlopen
from zipfile import BadZipFile, ZipFile

DOCUMENT_SIZE_EXCEEDED = "Размер документа превышает 16 МиБ."
LOCAL_FILE_URL_REQUIRED = "Ожидается локальная ссылка file."
UNPACKED_DOCUMENT_TOO_LARGE = "Слишком большой распакованный документ."
INVALID_DOCX = "Файл не является DOCX."

MAX_BYTES = 16 * 1024 * 1024


def load_document(source: str | Path) -> BytesIO:
    """Читает и проверяет DOCX по ссылке или локальному пути."""
    document_bytes = read_document_bytes(source)
    if len(document_bytes) > MAX_BYTES:
        raise ValueError(DOCUMENT_SIZE_EXCEEDED)

    stream = BytesIO(document_bytes)
    validate_archive_size(stream)
    stream.seek(0)
    return stream


def read_document_bytes(source: str | Path) -> bytes:
    """Читает содержимое с ограничением на размер входных данных."""
    url = urlsplit(str(source))
    if url.scheme in {"http", "https"}:
        with urlopen(str(source), timeout=30) as response:
            return response.read(MAX_BYTES + 1)

    if url.scheme == "file" and url.netloc not in {"", "localhost"}:
        raise ValueError(LOCAL_FILE_URL_REQUIRED)
    path = Path(url2pathname(url.path)) if url.scheme == "file" else Path(source)
    with path.open("rb") as stream:
        return stream.read(MAX_BYTES + 1)


def validate_archive_size(stream: BytesIO) -> None:
    """Проверяет формат архива и размер распакованного DOCX."""
    try:
        with ZipFile(stream) as archive:
            uncompressed_size = sum(entry.file_size for entry in archive.infolist())
            if uncompressed_size > 4 * MAX_BYTES:
                raise ValueError(UNPACKED_DOCUMENT_TOO_LARGE)
    except BadZipFile:
        raise ValueError(INVALID_DOCX) from None
