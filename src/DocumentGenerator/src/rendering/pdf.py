import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore

from fastapi import HTTPException, Response


MAX_DOCX_BYTES = 48 * 1024 * 1024
slots = BoundedSemaphore(2)


def pdf_response(content: bytes) -> Response:
    """Экспортирует тот же DOCX в PDF с его оформлением."""
    if len(content) > MAX_DOCX_BYTES:
        raise HTTPException(413, "Документ слишком большой для предпросмотра.")
    if not slots.acquire(timeout=5):
        raise HTTPException(503, "Предпросмотр занят. Попробуйте ещё раз.")
    try:
        with TemporaryDirectory(prefix="volga-preview-") as temp:
            return Response(export_pdf(Path(temp), content), media_type="application/pdf")
    except (OSError, subprocess.SubprocessError) as error:
        raise HTTPException(503, "Не удалось открыть предпросмотр PDF.") from error
    finally:
        slots.release()


def export_pdf(directory: Path, content: bytes) -> bytes:
    """Запускает конвертацию с отдельным временным профилем."""
    source = directory / "document.docx"
    source.write_bytes(content)
    profile = (directory / "profile").as_uri()
    subprocess.run(["libreoffice", f"-env:UserInstallation={profile}", "--headless", "--norestore",
                    "--convert-to", "pdf:writer_pdf_Export", "--outdir", str(directory), str(source)],
                   check=True, timeout=40, capture_output=True)
    pdf = source.with_suffix(".pdf").read_bytes()
    if not pdf.startswith(b"%PDF-"):
        raise OSError("LibreOffice не сохранил PDF.")
    return pdf
