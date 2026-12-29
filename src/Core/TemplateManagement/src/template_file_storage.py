import os
import re
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path
from stat import S_ISREG
from tempfile import NamedTemporaryFile

from pydantic_settings import SettingsConfigDict
from volgaask_settings import EnvironmentOptions

FILE_KEY = re.compile(r"[a-f0-9]{64}")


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
    if not FILE_KEY.fullmatch(key):
        raise ValueError("Некорректный ключ файла шаблона.")
    return storage_root() / key


class TemplateStorageOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="TEMPLATE_", frozen=True)

    storage_root: Path = Path("/storage/templates")


def storage_root() -> Path:
    return TemplateStorageOptions.from_environment().storage_root


def old_file_keys(cutoff: float) -> Iterator[str]:
    root = storage_root()
    if not root.is_dir() or root.is_symlink():
        return
    for path in root.iterdir():
        if FILE_KEY.fullmatch(path.name) and is_old_file(path, cutoff):
            yield path.name


def is_old_file(path: Path, cutoff: float) -> bool:
    try:
        file_stat = path.lstat()
    except FileNotFoundError:
        return False
    return S_ISREG(file_stat.st_mode) and file_stat.st_mtime < cutoff
