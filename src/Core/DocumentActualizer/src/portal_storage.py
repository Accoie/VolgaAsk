from io import BytesIO
from pathlib import Path
from uuid import UUID

from portal import fetch_portal_pdf


class PortalVersionChangedError(Exception):
    """Файл на портале изменился после синхронизации."""

    def __init__(self, checksum: str, etag: str | None):
        super().__init__("Редакция PDF изменилась")
        self.checksum = checksum
        self.etag = etag


def preview_pdf(url: str) -> bytes:
    with BytesIO() as preview:
        fetch_portal_pdf(url, preview)
        return preview.getvalue()


def import_pdf(url: str, checksum: str | None, directory: Path, document_id: UUID) -> tuple[str, str | None]:
    """Сохраняет только выбранную редакцию. Регистрация в БД идёт после закрытия файла."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{document_id}.pdf"
    output = path.open("xb")
    try:
        with output:
            actual, etag = fetch_portal_pdf(url, output)
            if checksum is not None and actual != checksum:
                raise PortalVersionChangedError(actual, etag)
            return actual, etag
    except Exception:
        path.unlink(missing_ok=True)
        raise
