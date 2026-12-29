import re
from collections.abc import Iterator
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from lxml import etree

WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
COMPONENT_NS = "urn:volgaask:component:v1"
COMPONENT_LABEL = f"{{{COMPONENT_NS}}}label"
SPECIAL = {WORD + "tab": "\t", WORD + "br": "\n", WORD + "cr": "\n"}
HIDDEN_REVISIONS = (WORD + "del", WORD + "moveFrom")
PART = re.compile(r"word/(document|header\d+|footer\d+)\.xml")


def read_docx_parts(content: bytes):
    """Проверяет DOCX и открывает редактируемые части."""
    try:
        with ZipFile(BytesIO(content)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 48 * 1024 * 1024:
                raise ValueError("Слишком большой бланк.")
            parser = etree.XMLParser(resolve_entities=False)
            parts = {
                name: etree.fromstring(archive.read(name), parser)
                for name in sorted(archive.namelist())
                if PART.fullmatch(name)
            }
            if "word/document.xml" not in parts:
                raise ValueError("В файле нет документа Word.")
        return parts
    except (BadZipFile, etree.XMLSyntaxError) as error:
        raise ValueError("Не удалось открыть бланк DOCX.") from error


def iter_visible_paragraphs(root: etree._Element) -> Iterator[str]:
    """Читает абзацы без удалённых фрагментов и повторов из вложенных надписей."""
    for paragraph in root.iter(WORD + "p"):
        if next(paragraph.iterancestors(*HIDDEN_REVISIONS), None) is not None:
            continue
        yield "".join(text for _, text in iter_paragraph_tokens(paragraph, visible_only=True))


def iter_paragraph_tokens(
    paragraph: etree._Element, *, visible_only: bool = False
) -> Iterator[tuple[etree._Element, str]]:
    """Учитывает только текст своего абзаца. Табуляторы в настройках абзаца пропускаются."""
    for node in paragraph.iter():
        if node.tag not in SPECIAL and node.tag != WORD + "t":
            continue
        if node.tag == WORD + "tab":
            parent = node.getparent()
            if parent is None or parent.tag != WORD + "r":
                continue
        if not visible_only and node.tag == WORD + "br" and node.get(WORD + "type") not in (None, "textWrapping"):
            continue
        if next(node.iterancestors(WORD + "p"), None) is not paragraph:
            continue
        if visible_only and next(node.iterancestors(*HIDDEN_REVISIONS), None) is not None:
            continue
        yield node, SPECIAL.get(node.tag, node.text or "")
