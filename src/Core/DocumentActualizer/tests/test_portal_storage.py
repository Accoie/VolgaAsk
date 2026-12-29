import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import requests

from portal_storage import PortalVersionChangedError, import_pdf, preview_pdf

URL = "https://www.volgatech.net/document.pdf"
PDF = b"%PDF-1.7 fixture"
CHECKSUM = hashlib.sha256(PDF).hexdigest()


def download(url, output):
    output.write(PDF)
    return CHECKSUM, None


class PortalStorageTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.key = uuid4()

    @patch("portal_storage.fetch_portal_pdf", download)
    def test_preview_returns_bytes_and_import_saves_only_selected_document(self):
        self.assertEqual(preview_pdf(URL), PDF)
        self.assertEqual(list(self.directory.iterdir()), [])
        self.assertEqual(import_pdf(URL, None, self.directory, self.key), (CHECKSUM, None))
        path = self.directory / f"{self.key}.pdf"
        self.assertEqual(list(self.directory.iterdir()), [path])
        self.assertEqual(path.read_bytes(), PDF)
        with self.assertRaises(FileExistsError):
            import_pdf(URL, CHECKSUM, self.directory, self.key)
        self.assertEqual(path.read_bytes(), PDF)

    @patch("portal_storage.fetch_portal_pdf", download)
    def test_changed_version_is_not_published(self):
        with self.assertRaises(PortalVersionChangedError):
            import_pdf(URL, "0" * 64, self.directory, self.key)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_interrupted_download_removes_partial_file(self):
        def interrupt(url, output):
            output.write(PDF[:5])
            raise requests.Timeout()

        with patch("portal_storage.fetch_portal_pdf", interrupt), self.assertRaises(requests.Timeout):
            import_pdf(URL, CHECKSUM, self.directory, self.key)
        self.assertEqual(list(self.directory.iterdir()), [])
