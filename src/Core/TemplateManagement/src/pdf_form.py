from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from template_contracts.docx_parts import read_docx_parts


def convert_pdf_to_docx(content):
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
            raise ValueError("Не удалось преобразовать PDF-бланк в DOCX.") from error
    if not has_editable_text(result):
        raise ValueError("В PDF нет редактируемого текста.")
    return result


def has_editable_text(content: bytes) -> bool:
    """Проверяет наличие текста в абзацах преобразованного бланка."""
    namespaces = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    return any(part.xpath(".//w:p//w:t[normalize-space()]", namespaces=namespaces)
               for part in read_docx_parts(content).values())
