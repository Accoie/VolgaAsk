import unittest

from template_management.portal import parse_template_catalog, resolve_university_url


class TemplatePortalTest(unittest.TestCase):
    def test_catalog_lists_word_and_pdf_forms_with_service_titles(self):
        # Arrange
        page = """
        <details><summary>Академический отпуск</summary>
          <a href="/form.docx">Заявление</a>
          <a href="/consent.pdf">Согласие PDF</a>
          <a href="/manual.pdf">Инструкция PDF</a>
        </details>
        """

        # Act
        items = parse_template_catalog(page)

        # Assert
        self.assertEqual([(form["filename"], form["title"]) for form in items.values()], [
            ("form.docx", "Академический отпуск"),
            ("consent.pdf", "Академический отпуск — Согласие"),
        ])

    def test_download_redirect_cannot_leave_university_hosts(self):
        # Arrange
        source = "https://news.volgatech.net/form.docx"

        # Act & Assert
        self.assertIsNone(resolve_university_url(source, "https://example.org/form.docx"))
