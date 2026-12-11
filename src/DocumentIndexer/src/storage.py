import os
from pathlib import Path
from uuid import UUID

from settings import ROOT

KB_ROOT = Path(os.getenv("KB_ROOT", ROOT.parent.parent / "storage" / "kb"))
INVALID_FILE_PATH = "Некорректный путь к PDF в хранилище."


def original_path(document_id: UUID) -> Path:
    raw = KB_ROOT.resolve() / "raw"
    if raw.resolve() != raw:
        raise ValueError(INVALID_FILE_PATH)
    return raw / f"{document_id}.pdf"


def resolve_pdf_path(document_id: UUID, file_path: str | None) -> Path:
    """Разрешает только канонический путь к PDF указанного документа."""
    path = original_path(document_id)
    if file_path != f"raw/{path.name}" or path.resolve() != path:
        raise ValueError(INVALID_FILE_PATH)
    return path
