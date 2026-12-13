import os
from io import BytesIO
from pathlib import Path
from urllib.parse import SplitResult, unquote, urlsplit
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

MAX_BYTES = 16 * 1024 * 1024


def load_document(source: str | Path) -> BytesIO:
    """Читает и проверяет DOCX по ссылке или локальному пути."""
    document_bytes = read_document_bytes(source)
    if len(document_bytes) > MAX_BYTES:
        raise ValueError("Размер документа превышает 16 МиБ.")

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

    path = _local_file_path(url) if url.scheme == "file" else Path(source)
    with path.open("rb") as stream:
        return stream.read(MAX_BYTES + 1)


def _local_file_path(url: SplitResult) -> Path:
    """Преобразует локальную file-ссылку в путь текущей ОС."""
    path = unquote(url.path)
    if url.netloc not in {"", "localhost"} or path.replace("\\", "/").startswith("//"):
        raise ValueError("Ожидается локальная ссылка file.")

    # В file:///C:/ перед буквой диска есть дополнительный слеш.
    if os.name == "nt" and path.startswith("/") and path[2:3] == ":":
        path = path[1:]
    return Path(path)


def validate_archive_size(stream: BytesIO) -> None:
    """Проверяет формат архива и размер распакованного DOCX."""
    try:
        with ZipFile(stream) as archive:
            uncompressed_size = sum(entry.file_size for entry in archive.infolist())
            if uncompressed_size > 4 * MAX_BYTES:
                raise ValueError("Слишком большой распакованный документ.")
    except BadZipFile:
        raise ValueError("Файл не является DOCX.") from None
