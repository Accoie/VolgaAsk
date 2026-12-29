from pathlib import Path
from uuid import UUID

from pydantic_settings import SettingsConfigDict
from volgaask_settings import EnvironmentOptions

from settings import STORAGE_ROOT

INVALID_FILE_PATH = "Некорректный путь к PDF в хранилище."


class KnowledgeStorageOptions(EnvironmentOptions):
    model_config = SettingsConfigDict(env_prefix="KB_", frozen=True)

    root: Path = STORAGE_ROOT / "kb"


def _checked_path(folder: str, key: str) -> Path:
    path = KnowledgeStorageOptions.from_environment().root.resolve() / folder / f"{key}.pdf"
    if path.resolve() != path:
        raise ValueError(INVALID_FILE_PATH)
    return path


def original_pdf_path(document_id: UUID) -> Path:
    return _checked_path("raw", str(document_id))


def uploaded_pdf_path(document_id: UUID) -> Path:
    return _checked_path("uploads", str(document_id))


def resolve_pdf_path(document_id: UUID, file_path: str | None) -> Path:
    """Выбирает локальный файл по записи БД, включая ранее загруженные оригиналы."""
    original = original_pdf_path(document_id)
    if file_path is not None and file_path != f"raw/{original.name}":
        raise ValueError(INVALID_FILE_PATH)
    if original.is_file():
        return original
    return uploaded_pdf_path(document_id)
