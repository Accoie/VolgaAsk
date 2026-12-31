from io import BytesIO

from docx import Document
from template_management import recognition_layout
from template_management.template_file_storage import save_file


def test_layout_preserves_split_markers_neighbors_and_table_labels(tmp_path, monkeypatch):
    monkeypatch.setenv("TEMPLATE_STORAGE_ROOT", str(tmp_path))
    document = Document()
    paragraph = document.add_paragraph("С {{sta")
    paragraph.add_run("rt}} по {{end}}")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Начало периода"
    table.cell(0, 1).text = "{{start}}"
    document.add_paragraph("Служебное примечание " * 30)
    document.add_paragraph("Подпись {{person}}")
    content = BytesIO()
    document.save(content)

    layout = recognition_layout.load_field_layout(save_file(content.getvalue()))

    assert len(layout) == 2
    assert layout[0].startswith("С {{start}} по {{end}}\nНачало периода\n{{start}}")
    assert layout[1].endswith("Подпись {{person}}")


def test_layout_budget_preserves_complete_markers():
    text = "С {{first}} до {{second}}"
    excerpts = recognition_layout._field_excerpts(text, len(text) - 1)

    assert list(excerpts) == ["С {{first}} до"]


def test_unreadable_layout_does_not_prevent_extraction(tmp_path, monkeypatch):
    monkeypatch.setenv("TEMPLATE_STORAGE_ROOT", str(tmp_path))
    assert recognition_layout.load_field_layout(save_file(b"invalid")) == []
