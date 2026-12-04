import re
from io import BytesIO
from zipfile import BadZipFile, ZipFile

from lxml import etree
from pydantic import BaseModel, Field

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
MARKER = re.compile(r"\{\{\s*([a-z][a-z0-9_]*)\s*\}\}")
PART = re.compile(r"word/(document|header\d+|footer\d+)\.xml")
SPECIAL = {W + "tab": "\t", W + "br": "\n", W + "cr": "\n"}
COMPONENT_NS = "urn:volgaask:component:v1"
COMPATIBILITY_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"


class Edit(BaseModel):
    paragraph: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    component: str | None = None
    text: str = Field(default="", max_length=4000)
    delete_paragraph: bool = Field(default=False, alias="deleteParagraph")


def tokens(paragraph):
    """Читает текстовые узлы абзаца в порядке документа."""
    for node in paragraph.iter():
        if node.tag not in SPECIAL and node.tag != W + "t":
            continue
        if node.tag == W + "br" and node.get(W + "type") not in (None, "textWrapping"):
            continue
        if next(node.iterancestors(W + "p")) is paragraph:
            yield node, SPECIAL.get(node.tag, node.text or "")


def replace_range(paragraph, start, end, value, component_label=None):
    """Заменяет диапазон с сохранением оформления соседних фрагментов."""
    nodes = list(tokens(paragraph))
    if not 0 <= start <= end <= sum(len(text) for _, text in nodes):
        raise ValueError("Выделите текст внутри одного абзаца.")
    offset = 0
    inserted = False
    for node, text in nodes:
        left, right = offset, offset + len(text)
        offset = right
        if right <= start or left >= end:
            continue
        before = text[:max(0, start - left)]
        after = text[max(0, end - left):]
        if node.tag != W + "t":
            node.tag = W + "t"
            node.attrib.clear()
        if not inserted and component_label and value and not any(c in value for c in "\t\n"):
            write_component(node, before, value, after, component_label)
        else:
            write_text(node, before + ("" if inserted else value) + after)
        inserted = True
    if start == end:
        insert_at(paragraph, nodes, start, value)


def write_component(node, before, value, after, label):
    """Отмечает только вставленный текст, сохраняя оформление исходного run."""
    write_text(node, before)
    component = etree.Element(W + "t", nsmap={"va": COMPONENT_NS})
    component.set(f"{{{COMPATIBILITY_NS}}}Ignorable", "va")
    component.set(f"{{{COMPONENT_NS}}}label", label)
    node.addnext(component)
    write_text(component, value)
    if after:
        suffix = etree.Element(W + "t")
        component.addnext(suffix)
        write_text(suffix, after)


def insert_at(paragraph, nodes, position, value):
    """Вставляет текст в позицию курсора."""
    offset = 0
    for node, text in nodes:
        if node.tag == W + "t" and offset <= position <= offset + len(text):
            index = position - offset
            write_text(node, text[:index] + value + text[index:])
            return
        if position == offset:
            added = etree.Element(W + "t")
            node.addprevious(added)
            write_text(added, value)
            return
        offset += len(text)
    run = etree.SubElement(paragraph, W + "r")
    added = etree.SubElement(run, W + "t")
    write_text(added, value)


def write_text(node, value):
    """Сохраняет пробелы, табуляцию и переносы как элементы Word."""
    for index, part in enumerate(re.split(r"([\t\n])", value)):
        if index:
            sibling = etree.Element(W + {"\t": "tab", "\n": "br"}.get(part, "t"))
            node.addnext(sibling)
            node = sibling
        if node.tag == W + "t":
            node.text = part
            node.set(SPACE, "preserve")


class WordForm:
    def __init__(self, content: bytes):
        """Открывает редактируемые части исходного DOCX."""
        self.content = content
        try:
            with ZipFile(BytesIO(content)) as archive:
                if sum(entry.file_size for entry in archive.infolist()) > 48 * 1024 * 1024:
                    raise ValueError("Слишком большой бланк.")
                self.parts = {name: etree.fromstring(archive.read(name), etree.XMLParser(resolve_entities=False))
                              for name in sorted(archive.namelist()) if PART.fullmatch(name)}
                if "word/document.xml" not in self.parts:
                    raise ValueError("В файле нет документа Word.")
        except (BadZipFile, etree.XMLSyntaxError) as error:
            raise ValueError("Не удалось открыть бланк DOCX.") from error
        self.paragraphs = [p for root in self.parts.values() for p in root.iter(W + "p")]

    def blocks(self):
        """Готовит абзацы для выделения текста в редакторе."""
        result = []
        for paragraph in self.paragraphs:
            alignment = paragraph.find(f"{W}pPr/{W}jc")
            result.append({"text": "".join(text for _, text in tokens(paragraph)),
                           "align": alignment.get(W + "val") if alignment is not None else None})
        return result

    def edit(self, edits, components):
        """Применяет правки сотрудника последовательно."""
        for edit in edits:
            if edit.paragraph >= len(self.paragraphs) or self.paragraphs[edit.paragraph].getparent() is None:
                raise ValueError("Абзац изменился. Откройте шаблон заново.")
            paragraph = self.paragraphs[edit.paragraph]
            if edit.delete_paragraph:
                self.delete_paragraph(paragraph)
                continue
            value = edit.text
            if edit.component is not None:
                if edit.component not in components:
                    raise ValueError("Неизвестный компонент.")
                value = "{{ " + edit.component + " }}"
            replace_range(paragraph, edit.start, edit.end, value)

    @staticmethod
    def delete_paragraph(paragraph):
        """Удаляет абзац, оставляя обязательный абзац ячейки и границы секций."""
        parent = paragraph.getparent()
        properties = paragraph.find(W + "pPr")
        keep_section = properties is not None and properties.find(W + "sectPr") is not None
        keep_cell = parent.tag == W + "tc" and paragraph is parent[-1]
        if keep_section or keep_cell:
            for child in list(paragraph):
                if child is not properties:
                    paragraph.remove(child)
        else:
            parent.remove(paragraph)

    def mark_layout(self):
        """Помечает абзацы для привязки выделения к исходному DOCX."""
        existing = (int(node.get(W + "id", "0")) for root in self.parts.values()
                    for node in root.iter(W + "bookmarkStart"))
        first_id = max(existing, default=0) + 1
        for index, paragraph in enumerate(self.paragraphs):
            if paragraph.getparent() is None:
                continue
            identifier = str(first_id + index)
            start = etree.Element(W + "bookmarkStart", {W + "id": identifier, W + "name": f"va_edit_para_{index}"})
            paragraph.insert(1 if len(paragraph) and paragraph[0].tag == W + "pPr" else 0, start)
            etree.SubElement(paragraph, W + "bookmarkEnd", {W + "id": identifier})

    def keys(self):
        """Возвращает уникальные поля в порядке заполнения."""
        return list(dict.fromkeys(key for paragraph in self.attached() for key in MARKER.findall(
            "".join(value for _, value in tokens(paragraph)))))

    def attached(self):
        """Возвращает абзацы, которые входят в текущий документ."""
        return (paragraph for root in self.parts.values() for paragraph in root.iter(W + "p"))

    def fill(self, values, labels=None):
        """Подставляет данные в маркеры как обычный текст Word."""
        for paragraph in self.attached():
            text = "".join(value for _, value in tokens(paragraph))
            for match in reversed(list(MARKER.finditer(text))):
                key = match[1]
                replace_range(paragraph, match.start(), match.end(), values[key], labels.get(key) if labels else None)

    def serialize(self):
        """Сохраняет изменённые части в копию исходного файла."""
        result = BytesIO()
        with ZipFile(BytesIO(self.content)) as original, ZipFile(result, "w") as output:
            for entry in original.infolist():
                root = self.parts.get(entry.filename)
                data = original.read(entry) if root is None else etree.tostring(root, encoding="UTF-8", xml_declaration=True)
                output.writestr(entry, data)
        return result.getvalue()
