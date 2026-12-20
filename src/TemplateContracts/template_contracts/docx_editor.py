import re
from io import BytesIO
from zipfile import ZipFile

from lxml import etree
from .docx_parts import read_parts

from .template_models import Edit

PARAGRAPH_CHANGED = "Абзац изменился. Откройте шаблон заново."

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"
MARKER = re.compile(r"\{\{\s*([a-z][a-z0-9_]*)\s*\}\}")
RUN_TEXT_SEPARATOR = re.compile(r"([\t\n])")
SPECIAL = {W + "tab": "\t", W + "br": "\n", W + "cr": "\n"}
COMPONENT_NS = "urn:volgaask:component:v1"
COMPATIBILITY_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def tokens(paragraph):
    """Читает текстовые узлы абзаца в порядке документа."""
    for node in paragraph.iter():
        if node.tag not in SPECIAL and node.tag != W + "t":
            continue
        # В w:tabs элемент w:tab задаёт позицию табуляции, символом он является только в w:r.
        if node.tag == W + "tab" and node.getparent().tag != W + "r":
            continue
        if node.tag == W + "br" and node.get(W + "type") not in (None, "textWrapping"):
            continue
        if next(node.iterancestors(W + "p")) is paragraph:
            yield node, SPECIAL.get(node.tag, node.text or "")


def replace_range(paragraph, start, end, value, component_label=None):
    """Заменяет диапазон с сохранением оформления соседних фрагментов."""
    nodes = list(tokens(paragraph))
    paragraph_text_length = sum(len(text) for _, text in nodes)
    if not 0 <= start <= end <= paragraph_text_length:
        raise ValueError("Выделите текст внутри одного абзаца.")
    if start == end:
        insert_at(paragraph, nodes, start, value)
        return

    offset = 0
    inserted = False
    for node, text in nodes:
        left, right = offset, offset + len(text)
        offset = right
        if right <= start or left >= end:
            continue
        before = text[:max(0, start - left)]
        after = text[max(0, end - left):]
        ensure_text_node(node)
        if inserted:
            write_text(node, before + after)
        else:
            replace_first_node(node, before, value, after, component_label)
            inserted = True


def replace_first_node(node, before: str, value: str, after: str, label: str | None) -> None:
    can_mark_component = bool(label and value)
    if can_mark_component:
        write_component(node, before, value, after, label)
        return
    write_text(node, before + value + after)


def ensure_text_node(node) -> None:
    if node.tag != W + "t":
        node.tag = W + "t"
        node.attrib.clear()


def write_component(node, before, value, after, label):
    """Отмечает только вставленный текст, сохраняя оформление исходного run."""
    write_text(node, before)
    component = etree.Element(W + "t", nsmap={"va": COMPONENT_NS})
    component.set(f"{{{COMPATIBILITY_NS}}}Ignorable", "va")
    node.addnext(component)
    last = write_text(component, value, label)
    if after:
        suffix = etree.Element(W + "t")
        last.addnext(suffix)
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


def write_text(node, value, label=None):
    """Сохраняет пробелы, табуляцию и переносы как элементы Word."""
    for index, part in enumerate(RUN_TEXT_SEPARATOR.split(value)):
        if index:
            sibling = etree.Element(W + {"\t": "tab", "\n": "br"}.get(part, "t"))
            node.addnext(sibling)
            node = sibling
        if node.tag == W + "t":
            if label and part:
                node.set(f"{{{COMPONENT_NS}}}label", label)
            node.text = part
            node.set(SPACE, "preserve")
    return node


class DocxEditor:
    def __init__(self, content: bytes):
        """Открывает редактируемые части исходного DOCX."""
        self.content = content
        self.parts = read_parts(content)
        self.paragraphs = [p for root in self.parts.values() for p in root.iter(W + "p")]

    def blocks(self):
        """Готовит абзацы для выделения текста в редакторе."""
        result = []
        for paragraph in self.paragraphs:
            alignment = paragraph.find(f"{W}pPr/{W}jc")
            result.append({"text": "".join(text for _, text in tokens(paragraph)),
                           "align": alignment.get(W + "val") if alignment is not None else None})
        return result

    def apply_paragraph_edits(self, paragraph_edits, components):
        """Применяет правки сотрудника последовательно."""
        for paragraph_edit in paragraph_edits:
            if paragraph_edit.paragraph >= len(self.paragraphs):
                raise ValueError(PARAGRAPH_CHANGED)
            paragraph = self.paragraphs[paragraph_edit.paragraph]
            if paragraph.getparent() is None:
                raise ValueError(PARAGRAPH_CHANGED)
            if paragraph_edit.delete_paragraph:
                self.delete_paragraph(paragraph)
                continue
            replacement_text = paragraph_edit.text
            component_key = paragraph_edit.component
            if component_key is not None:
                if component_key not in components:
                    raise ValueError("Неизвестный компонент.")
                replacement_text = "{{ " + component_key + " }}"
            replace_range(paragraph, paragraph_edit.start, paragraph_edit.end, replacement_text)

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
