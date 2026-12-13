import pytest
from docx import Document

from document_review.docx_input.loading import load_document
from document_review.docx_input.text_extraction import extract_text


def test_load_document_reads_local_path_and_file_url(applicant_docx):
    # Arrange
    expected = applicant_docx.read_bytes()

    # Act
    with load_document(applicant_docx) as local, load_document(applicant_docx.as_uri()) as url:
        # Assert
        assert local.read() == url.read() == expected


def test_load_document_decodes_localhost_url(applicant_docx):
    source = applicant_docx.rename(applicant_docx.with_name("Мой документ #1.docx"))
    url = source.as_uri().replace("file:///", "file://localhost/", 1)

    with load_document(url) as stream:
        assert stream.read() == source.read_bytes()


@pytest.mark.parametrize("url", ["file://server/share/doc.docx", "file:////server/share/doc.docx"])
def test_load_document_rejects_remote_file_url(url):
    with pytest.raises(ValueError, match="локальная ссылка"):
        load_document(url)


def test_load_document_rejects_non_zip_input(tmp_path):
    # Arrange
    source = tmp_path / "broken.docx"
    source.write_text("not a DOCX")

    # Act & Assert
    with pytest.raises(ValueError, match="не является DOCX"):
        load_document(source)


def test_extract_text_preserves_text_tables_and_headers_without_metadata(tmp_path):
    # Arrange
    document = Document()
    document.core_properties.author = "Вымышленный автор"
    document.add_paragraph("Заявление")
    table = document.add_table(1, 2)
    table.cell(0, 1).text = "Итого"
    table.cell(0, 0).text = "Сумма: 150 000 рублей"
    document.sections[0].header.paragraphs[0].text = "Верхний колонтитул"
    document.sections[0].footer.paragraphs[0].text = "Нижний колонтитул"
    source = tmp_path / "layout.docx"

    # Act
    document.save(source)
    with load_document(source) as stream:
        result = extract_text(stream)

    # Assert
    assert result.paragraphs == [
        "Заявление", "Сумма: 150 000 рублей", "Итого", "Верхний колонтитул", "Нижний колонтитул",
    ]
    assert "Сумма: 150 000 рублей\tИтого" in result.format(result.paragraphs)
