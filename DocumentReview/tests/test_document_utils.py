import pytest
from docx import Document

from document_review.document_utils import clean_copy, load_document, paragraphs


def test_load_document_reads_local_path_and_file_url(applicant_docx):
    # Arrange
    expected = applicant_docx.read_bytes()

    # Act
    with load_document(applicant_docx) as local, load_document(applicant_docx.as_uri()) as url:
        # Assert
        assert local.read() == url.read() == expected


def test_load_document_rejects_non_zip_input(tmp_path):
    # Arrange
    source = tmp_path / "broken.docx"
    source.write_text("not a DOCX")

    # Act & Assert
    with pytest.raises(ValueError, match="не является DOCX"):
        load_document(source)


def test_clean_copy_preserves_text_tables_and_headers_without_metadata(tmp_path):
    # Arrange
    document = Document()
    document.core_properties.author = "Вымышленный автор"
    document.add_paragraph("Заявление")
    document.add_table(1, 1).cell(0, 0).text = "Сумма: 150 000 рублей"
    document.sections[0].header.paragraphs[0].text = "Верхний колонтитул"
    document.sections[0].footer.paragraphs[0].text = "Нижний колонтитул"
    source = tmp_path / "layout.docx"

    # Act
    copy, _ = clean_copy(document)
    copy.save(source)

    # Assert
    assert paragraphs(source.read_bytes()) == [
        "Заявление", "Сумма: 150 000 рублей", "Верхний колонтитул", "Нижний колонтитул",
    ]
    assert copy.tables[0].cell(0, 0).text == "Сумма: 150 000 рублей"
    assert copy.sections[0].header.paragraphs[0].text == "Верхний колонтитул"
    assert copy.sections[0].footer.paragraphs[0].text == "Нижний колонтитул"
    assert copy.core_properties.author != document.core_properties.author
