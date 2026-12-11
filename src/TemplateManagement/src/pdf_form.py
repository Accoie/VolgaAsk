from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .docx_parts import read_parts

PDF_CONVERSION_FAILED = "Не удалось преобразовать PDF-бланк в DOCX."
MISSING_EDITABLE_PDF_TEXT = "В PDF нет редактируемого текста."


def convert_pdf(content):
    """Готовит редактируемую копию PDF-бланка."""
    from pdf2docx import Converter

    with TemporaryDirectory(prefix="volga-form-") as directory:
        source = Path(directory) / "source.pdf"
        target = Path(directory) / "form.docx"
        source.write_bytes(content)
        try:
            with closing(Converter(str(source))) as converter:
                converter.convert(str(target), ignore_page_error=False)
            result = target.read_bytes()
        except Exception as error:
            raise ValueError(PDF_CONVERSION_FAILED) from error
    if not has_editable_text(result):
        raise ValueError(MISSING_EDITABLE_PDF_TEXT)
    return result


def has_editable_text(content: bytes) -> bool:
    """Проверяет наличие текста в абзацах преобразованного бланка."""
    namespaces = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    return any(part.xpath(".//w:p//w:t[normalize-space()]", namespaces=namespaces)
               for part in read_parts(content).values())
