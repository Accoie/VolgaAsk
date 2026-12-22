import hashlib
import unittest
from io import BytesIO
from unittest.mock import patch

import requests

from portal import PAGE, fetch_portal_pdf, parse_document_listing, resolve_portal_url


class PortalPdfTest(unittest.TestCase):
    def test_listing_preserves_the_original_url_title_and_decoded_filename(self):
        # Arrange
        url = "https://www.volgatech.net/upload/Приказ%20№%20784-П%20%28редакция%29%20%2520.pdf"
        title = "Приказ об утверждении положения о закупке"
        html = f'<a href="{url}">{title}</a>'

        # Act
        documents = parse_document_listing(html)

        # Assert
        self.assertEqual(documents, {url: (title, "Приказ № 784-П (редакция) %20.pdf")})

    def test_download_encodes_raw_characters_without_reencoding_escapes(self):
        # Arrange
        url = "https://www.volgatech.net/upload/№ 100% %23%2520.pdf?info=%26"
        pdf = b"%PDF-1.7\nSynthetic fixture"
        response = requests.Response()
        response.status_code = 200
        response.raw = BytesIO(pdf)
        destination = BytesIO()

        # Act
        with patch("requests.sessions.Session.send", return_value=response) as send:
            checksum, _ = fetch_portal_pdf(url, destination)

        # Assert
        request = send.call_args.args[0]
        self.assertEqual(
            request.url,
            "https://www.volgatech.net/upload/%E2%84%96%20100%25%20%23%2520.pdf?info=%26",
        )
        self.assertEqual(destination.getvalue(), pdf)
        self.assertEqual(checksum, hashlib.sha256(pdf).hexdigest())

    def test_not_modified_reuses_checksum_without_reading_response_body(self):
        response = requests.Response()
        response.status_code = 304
        response.raw = BytesIO()
        previous = ("checksum", '"version"')

        with patch("requests.sessions.Session.send", return_value=response) as send:
            result = fetch_portal_pdf("https://www.volgatech.net/form.pdf", previous=previous)

        self.assertEqual(send.call_args.args[0].headers["If-None-Match"], previous[1])
        self.assertEqual(result, previous)

    def test_listing_treats_download_attribute_as_metadata(self):
        # Arrange
        html = r'<a href="/upload/doc.pdf" download="..\../Приказ № 7.pdf">Приказ о закупке</a>'

        # Act
        documents = parse_document_listing(html)

        # Assert
        self.assertEqual(
            documents,
            {"https://www.volgatech.net/upload/doc.pdf": ("Приказ о закупке", "Приказ № 7.pdf")},
        )

    def test_rejects_ambiguous_urls_and_credentials(self):
        # Act & Assert
        for link in (
            "https://@www.volgatech.net/a.pdf",
            "https://www.volgatech.net\\a.pdf",
            "/upload/приказ\na.pdf",
            "https://www.volgatech.net.example.com/a.pdf",
        ):
            with self.subTest(link=link):
                self.assertIsNone(resolve_portal_url(PAGE, link))
