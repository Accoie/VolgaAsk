from io import BytesIO

from docx import Document

from template_management.template_models import Edit
from template_management.docx_editor import DocxEditor


def test_component_in_formatted_text_and_table():
    """Проверяет повторную подстановку и оформление исходного DOCX."""
    document = Document()
    paragraph = document.add_paragraph()
    paragraph.add_run("От ")
    paragraph.add_run("фами").bold = True
    paragraph.add_run("лия, студента")
    document.add_table(1, 1).cell(0, 0).text = "Подпись: ___"
    original = BytesIO()
    document.save(original)

    form = DocxEditor(original.getvalue())
    paragraph_edits = [
        Edit(paragraph=0, start=3, end=10, component="student"),
        Edit(paragraph=1, start=9, end=12, component="student"),
    ]
    form.apply_paragraph_edits(paragraph_edits, {"student"})
    assert form.keys() == ["student"]
    saved = DocxEditor(form.serialize())
    saved.fill({"student": "Иванов & сын"}, {"student": "ФИО студента"})
    result = Document(BytesIO(saved.serialize()))
    assert result.paragraphs[0].text == "От Иванов & сын, студента"
    assert result.paragraphs[0].runs[1].bold
    assert result.tables[0].cell(0, 0).text == "Подпись: Иванов & сын"
    marked = [node for node in result.element.xpath(".//w:t") if node.get("{urn:volgaask:component:v1}label")]
    assert [node.text for node in marked] == ["Иванов & сын", "Иванов & сын"]


def test_word_edits_preserve_tabs_breaks_and_paragraph_addresses():
    """Проверяет правки абзацев и специальные символы Word."""
    document = Document()
    document.add_paragraph("Удалить")
    document.add_paragraph("СОГЛАСОВАНО\tПодпись\nДата")
    content = BytesIO()
    document.save(content)
    form = DocxEditor(content.getvalue())
    paragraph_edits = [
        Edit(paragraph=0, start=0, end=0, deleteParagraph=True),
        Edit(paragraph=1, start=11, end=20, text="\tФИО\n"),
    ]
    form.apply_paragraph_edits(paragraph_edits, {})
    result = Document(BytesIO(form.serialize()))
    assert [p.text for p in result.paragraphs] == ["СОГЛАСОВАНО\tФИО\nДата"]
