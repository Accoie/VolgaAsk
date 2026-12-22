import os
from pathlib import Path
from uuid import UUID

from settings import STORAGE_ROOT

KB_ROOT = Path(os.getenv("KB_ROOT", STORAGE_ROOT / "kb"))
INVALID_FILE_PATH = "Некорректный путь к PDF в хранилище."


def original_pdf_path(document_id: UUID) -> Path:
    original_pdf_directory = KB_ROOT.resolve() / "raw"
    if original_pdf_directory.resolve() != original_pdf_directory:
        raise ValueError(INVALID_FILE_PATH)
    return original_pdf_directory / f"{document_id}.pdf"


def resolve_pdf_path(document_id: UUID, file_path: str | None) -> Path:
    """Разрешает только канонический путь к PDF указанного документа."""
    path = original_pdf_path(document_id)
    if file_path != f"raw/{path.name}" or path.resolve() != path:
        raise ValueError(INVALID_FILE_PATH)
    return path
