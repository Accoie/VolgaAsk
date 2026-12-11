from io import BytesIO
import re
from zipfile import BadZipFile, ZipFile

from lxml import etree

DOCX_FORM_TOO_LARGE = "Слишком большой бланк."
MISSING_WORD_DOCUMENT = "В файле нет документа Word."
DOCX_FORM_OPEN_FAILED = "Не удалось открыть бланк DOCX."

PART = re.compile(r"word/(document|header\d+|footer\d+)\.xml")


def read_parts(content: bytes):
    """Проверяет DOCX и открывает редактируемые части."""
    try:
        with ZipFile(BytesIO(content)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 48 * 1024 * 1024:
                raise ValueError(DOCX_FORM_TOO_LARGE)
            parser = etree.XMLParser(resolve_entities=False)
            parts = {name: etree.fromstring(archive.read(name), parser)
                     for name in sorted(archive.namelist()) if PART.fullmatch(name)}
            if "word/document.xml" not in parts:
                raise ValueError(MISSING_WORD_DOCUMENT)
        return parts
    except (BadZipFile, etree.XMLSyntaxError) as error:
        raise ValueError(DOCX_FORM_OPEN_FAILED) from error
