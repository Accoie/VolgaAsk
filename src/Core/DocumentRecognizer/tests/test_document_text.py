from io import BytesIO
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
from document_recognizer import document_text
from document_recognizer.document_text import DOCX, read_document
from document_recognizer.schemas import MAX_TEXT_LENGTH, TextBlock
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from template_contracts.docx_parts import WORD


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16"])
def test_txt_preserves_line_order(encoding):
    blocks = read_document("Заявление\r\n\r\nГруппа ИВТ-21".encode(encoding), "text/plain")
    assert [block.text for block in blocks] == ["Заявление", "Группа ИВТ-21"]


def test_docx_joins_runs_and_reads_table_cells():
    file = BytesIO()
    with ZipFile(file, "w") as archive:
        archive.writestr(
            "word/document.xml",
            f"""
            <w:document xmlns:w="{WORD[1:-1]}"><w:body>
              <w:p><w:r><w:t>Заяв</w:t></w:r><w:r><w:t>ление</w:t></w:r></w:p>
              <w:tbl><w:tr><w:tc><w:p><w:r><w:t>ИВТ-21</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
            </w:body></w:document>""",
        )
    blocks = read_document(file.getvalue(), DOCX)
    assert [block.text for block in blocks] == ["Заявление", "ИВТ-21"]


def test_pdf_runs_ocr_only_on_pages_without_text(monkeypatch):
    file = BytesIO()
    pdf = Canvas(file)
    pdf.drawString(50, 700, "Application")
    pdf.showPage()
    pdf.rect(50, 700, 100, 50)
    pdf.save()
    ocr = Mock(return_value=[TextBlock(text="ИВТ-21", confidence=0.9, corners=[])])
    monkeypatch.setattr(document_text, "recognize_image", ocr)

    blocks = read_document(file.getvalue(), "application/pdf")

    assert [block.text for block in blocks] == ["Application", "ИВТ-21"]
    ocr.assert_called_once()


def test_pdf_rejects_too_many_pages_before_ocr(monkeypatch):
    monkeypatch.setattr(document_text, "MAX_PDF_PAGES", 1)
    file = BytesIO()
    pdf = Canvas(file)
    pdf.showPage()
    pdf.showPage()
    pdf.save()
    with pytest.raises(ValueError, match="страниц"):
        read_document(file.getvalue(), "application/pdf")


@pytest.mark.parametrize(
    ("media_type", "content"),
    [
        ("text/plain", b"\0binary"),
        ("text/plain", b"  "),
        ("text/plain", b"\xff"),
        ("text/plain", b"a" * (MAX_TEXT_LENGTH + 1)),
        ("application/pdf", b"broken"),
        (DOCX, b"broken"),
        ("application/zip", b"test"),
    ],
)
def test_rejects_invalid_files(media_type, content):
    with pytest.raises(ValueError):
        read_document(content, media_type)


@pytest.mark.parametrize(
    ("label", "width", "expected"),
    [
        ("1", 150, ["1", "Заявление"]),
        ("Header", 500, ["Header", "Заявление"]),
        ("Header", 40, ["Header"]),
    ],
)
def test_pdf_uses_ocr_for_scan_but_not_small_logo(monkeypatch, label, width, expected):
    file = BytesIO()
    pdf = Canvas(file, pagesize=(600, 800))
    pdf.drawInlineImage(Image.new("RGB", (50, 50)), 0, 0, width, width)
    pdf.drawString(5, 700, label)
    pdf.save()
    ocr = Mock(return_value=[TextBlock(text=text, confidence=1, corners=[]) for text in (label, "Заявление")])
    monkeypatch.setattr(document_text, "recognize_image", ocr)

    blocks = read_document(file.getvalue(), "application/pdf")

    assert [block.text for block in blocks] == expected
    assert ocr.call_count == len(expected) - 1


def test_nested_word_text_is_read_once_and_deleted_revisions_are_skipped():
    file = BytesIO()
    with ZipFile(file, "w") as archive:
        archive.writestr(
            "word/document.xml",
            f"""
            <w:document xmlns:w="{WORD[1:-1]}"><w:body>
              <w:p><w:r><w:t>Заявление</w:t><w:drawing><w:txbxContent>
                <w:p><w:r><w:t>Группа</w:t><w:tab/><w:t>ПС-43</w:t></w:r></w:p>
              </w:txbxContent></w:drawing></w:r>
              <w:del><w:r><w:t>Старое значение</w:t></w:r></w:del></w:p>
              <w:moveFrom><w:p><w:r><w:t>Прежняя группа</w:t></w:r></w:p></w:moveFrom>
            </w:body></w:document>""",
        )

    blocks = read_document(file.getvalue(), DOCX)

    assert [block.text for block in blocks] == ["Заявление", "Группа\tПС-43"]


@pytest.mark.parametrize("size, expected", [((201, 321), (503, 803)), ((1600, 3200), (1200, 2400))])
def test_pdf_ocr_preserves_fractional_scale_and_limits_large_pages(monkeypatch, size, expected):
    stream = BytesIO()
    pdf = Canvas(stream, pagesize=size)
    pdf.showPage()
    pdf.save()
    rendered = []

    def recognize(image):
        rendered.append(image.size)
        return [TextBlock(text="Заявление", confidence=1, corners=[])]

    monkeypatch.setattr(document_text, "recognize_image", recognize)
    read_document(stream.getvalue(), "application/pdf")

    assert rendered == [expected]
