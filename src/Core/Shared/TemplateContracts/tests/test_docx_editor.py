from io import BytesIO

from docx import Document
from docx.shared import Cm

from template_contracts.template_models import Edit
from template_contracts.docx_editor import DocxEditor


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
    assert form.field_keys() == ["student"]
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


def test_tab_stops_do_not_shift_component_selection_in_table():
    source = Document()
    paragraph = source.add_table(1, 1).cell(0, 0).paragraphs[0]
    paragraph.paragraph_format.tab_stops.add_tab_stop(Cm(2))
    paragraph.add_run("Дата окончания обучения: ")
    paragraph.add_run("__________")
    paragraph.add_run(" г.")
    stream = BytesIO()
    source.save(stream)
    editor = DocxEditor(stream.getvalue())
    assert editor.blocks()[0]["text"] == paragraph.text
    start = paragraph.text.index("_")
    edit = Edit(paragraph=0, start=start, end=start + 10, component="graduation_date")

    editor.apply_paragraph_edits([edit], {"graduation_date"})
    editor.fill({"graduation_date": "30.06.2027"})

    result = Document(BytesIO(editor.serialize())).tables[0].cell(0, 0).paragraphs[0]
    assert result.text == "Дата окончания обучения: 30.06.2027 г."
    assert len(result.paragraph_format.tab_stops) == 1


def test_multiline_component_marks_each_fragment_for_redaction():
    source = Document()
    source.add_paragraph("Адрес: {{address}}.")
    stream = BytesIO()
    source.save(stream)
    editor = DocxEditor(stream.getvalue())

    editor.fill({"address": "Город\nУлица\tДом"}, {"address": "Адрес"})

    rendered = Document(BytesIO(editor.serialize()))
    assert rendered.paragraphs[0].text == "Адрес: Город\nУлица\tДом."
    label = "{urn:volgaask:component:v1}label"
    marked = [node.text for node in rendered.element.iter() if node.get(label)]
    assert marked == ["Город", "Улица", "Дом"]
