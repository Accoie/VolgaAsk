from io import BytesIO
import re
from zipfile import BadZipFile, ZipFile

from lxml import etree


PART = re.compile(r"word/(document|header\d+|footer\d+)\.xml")


def read_parts(content: bytes):
    """Проверяет DOCX и открывает редактируемые части."""
    try:
        with ZipFile(BytesIO(content)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 48 * 1024 * 1024:
                raise ValueError("Слишком большой бланк.")
            parser = etree.XMLParser(resolve_entities=False)
            parts = {name: etree.fromstring(archive.read(name), parser)
                     for name in sorted(archive.namelist()) if PART.fullmatch(name)}
            if "word/document.xml" not in parts:
                raise ValueError("В файле нет документа Word.")
        return parts
    except (BadZipFile, etree.XMLSyntaxError) as error:
        raise ValueError("Не удалось открыть бланк DOCX.") from error
