import os
import re
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

INVALID_TEMPLATE_FILE_KEY = "Некорректный ключ файла шаблона."


def save_file(content: bytes) -> str:
    """Записывает файл атомарно и возвращает ключ его содержимого."""
    key = sha256(content).hexdigest()
    path = file_path(key)
    if path.is_file() and path.read_bytes() == content:
        return key

    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary.close()
            temporary_path.replace(path)
        finally:
            temporary.close()
            temporary_path.unlink(missing_ok=True)
    return key


def read_file(key: str) -> bytes:
    """Читает оригинал или зафиксированную редакцию."""
    return file_path(key).read_bytes()


def file_path(key: str) -> Path:
    """Принимает только ключи файлов из общего хранилища."""
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        raise ValueError(INVALID_TEMPLATE_FILE_KEY)
    return Path(os.getenv("TEMPLATE_STORAGE_ROOT", "/storage/templates")) / key
