from io import BytesIO
from pathlib import Path
from uuid import UUID

from portal import fetch_portal_pdf


class PortalVersionChanged(Exception):
    """Файл на портале изменился после синхронизации."""


def preview_pdf(url: str) -> bytes:
    with BytesIO() as preview:
        fetch_portal_pdf(url, preview)
        return preview.getvalue()


def import_pdf(url: str, checksum: str, directory: Path, document_id: UUID) -> None:
    """Сохраняет только выбранную редакцию. Регистрация в БД идёт после закрытия файла."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{document_id}.pdf"
    output = path.open("xb")
    try:
        with output:
            actual, _ = fetch_portal_pdf(url, output)
            if actual != checksum:
                raise PortalVersionChanged
    except Exception:
        path.unlink(missing_ok=True)
        raise
