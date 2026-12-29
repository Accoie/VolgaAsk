import os
import unittest
from datetime import datetime
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4

import requests
from api import app, save_document
from catalog_database import Base, CatalogDocument, CatalogSync, LibraryDocument
from fastapi import HTTPException
from main import CatalogMonitor, check_imported_versions, fetch_with_timeout_retry, sync_portal_catalog
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

OLD = "https://www.volgatech.net/old.pdf"
NEW = "https://www.volgatech.net/new.pdf"
ORDER = "Приказ № 528 от 2 июня 2022 г."


class SynchronizationTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        event.listen(
            self.engine, "connect", lambda db, _: db.create_function("gen_random_uuid", 0, lambda: uuid4().hex)
        )
        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.sessions = sessionmaker(self.engine)

    def sync(self, documents):
        html = "".join(f'<a href="{url}">{title}</a>' for url, title in documents.items())
        with patch("main.requests.get", return_value=Mock(content=html)):
            sync_portal_catalog(self.sessions)
            return check_imported_versions(self.sessions)

    def catalog(self):
        with self.sessions() as db:
            return {doc.url: doc for doc in db.scalars(select(CatalogDocument))}

    def register(self, status="ready"):
        self.sync({OLD: ORDER})
        with self.sessions.begin() as db:
            entry = db.scalars(select(CatalogDocument)).one()
            entry.checksum, entry.etag = "v1", '"tag1"'
            db.add(LibraryDocument(id=uuid4(), catalog_document_id=entry.id, status=status))

    @patch("main.fetch_portal_pdf")
    def test_only_html_until_document_is_ready(self, fetch):
        self.register("queued")
        self.sync({OLD: ORDER, NEW: ORDER})
        fetch.assert_not_called()
        self.assertIsNone(self.catalog()[NEW].checksum)

    @patch("main.fetch_portal_pdf")
    def test_changed_url_never_replaces_import_by_title(self, fetch):
        self.register()
        self.sync({NEW: ORDER})
        fetch.assert_not_called()
        catalog = self.catalog()
        self.assertFalse(catalog[OLD].available)
        self.assertNotEqual(catalog[OLD].id, catalog[NEW].id)

    @patch("main.fetch_portal_pdf")
    def test_checks_only_imports_and_remembers_detected_version(self, fetch):
        self.register()
        fetch.side_effect = [("v1", '"tag2"'), ("v2", '"tag3"'), ("v2", '"tag3"')]
        for checksum, tag in [("v1", '"tag1"'), ("v1", '"tag2"'), ("v2", '"tag3"')]:
            self.sync({OLD: ORDER, NEW: ORDER})
            fetch.assert_called_once_with(OLD, previous=(checksum, tag))
            fetch.reset_mock()
        self.assertEqual(self.catalog()[OLD].checksum, "v2")

    def test_first_import_records_checksum_and_etag_for_next_scan(self):
        self.sync({OLD: ORDER})
        entry = self.catalog()[OLD]
        self.assertIsNone(entry.checksum)
        version = ("first", '"tag"')
        with (
            TemporaryDirectory() as root,
            patch.dict(os.environ, KB_ROOT=root),
            patch.object(app.state, "sessions", self.sessions, create=True),
            patch("portal_storage.fetch_portal_pdf", return_value=version),
        ):
            self.assertEqual(save_document(entry.id, uuid4()), "first")
        saved = self.catalog()[OLD]
        self.assertEqual((saved.checksum, saved.etag), version)

    def test_failed_check_preserves_last_version(self):
        self.register()
        with patch("main.fetch_portal_pdf", side_effect=requests.ConnectionError), self.assertLogs(level="ERROR"):
            warning = self.sync({OLD: ORDER, NEW: ORDER})
        assert warning is not None
        self.assertIn("old.pdf", warning)
        self.assertNotIn("new.pdf", warning)
        self.assertEqual(self.catalog()[OLD].checksum, "v1")

    def test_timeout_retries_with_previous_version(self):
        previous = ("v1", '"v1"')
        with patch("main.fetch_portal_pdf", side_effect=[requests.Timeout(), previous]) as fetch:
            self.assertEqual(fetch_with_timeout_retry(OLD, previous), previous)
        self.assertEqual(fetch.call_count, 2)
        fetch.assert_called_with(OLD, previous=previous)

    def test_empty_listing_preserves_catalog_and_last_success_until_recovery(self):
        self.sync({OLD: ORDER})
        original = self.catalog()[OLD]
        last_success = datetime(2020, 1, 1)
        with self.sessions.begin() as db:
            db.add(CatalogSync(id=True, refreshed=last_success))

        with patch("main.requests.get", return_value=Mock(content="<html></html>")), self.assertLogs(level="ERROR"):
            CatalogMonitor(self.sessions).refresh_listing()

        self.assertTrue(self.catalog()[OLD].available)
        with self.sessions() as db:
            status = db.scalars(select(CatalogSync)).one()
            self.assertEqual(status.refreshed, last_success)
            self.assertTrue(status.error)

        page = Mock(content=f'<a href="{OLD}">{ORDER}</a>')
        with patch("main.requests.get", return_value=page), patch("main.fetch_portal_pdf", return_value=("v2", None)):
            CatalogMonitor(self.sessions).refresh_listing()

        with self.sessions() as db:
            status = db.scalars(select(CatalogSync)).one()
            self.assertIsNone(status.error)
            assert status.refreshed is not None
            self.assertGreater(status.refreshed, last_success)
        self.assertEqual(self.catalog()[OLD].id, original.id)

    def test_portal_failure_keeps_document_available(self):
        # Arrange
        self.sync({OLD: ORDER})

        # Act & Assert
        with (
            patch("main.requests.get", side_effect=requests.ConnectionError),
            self.assertRaises(requests.ConnectionError),
        ):
            sync_portal_catalog(self.sessions)

        # Assert
        self.assertTrue(self.catalog()[OLD].available)

    def test_conflict_records_new_version_and_discards_download(self):
        from pathlib import Path

        self.register()
        entry = self.catalog()[OLD]
        with TemporaryDirectory() as root, patch.dict(os.environ, KB_ROOT=root):
            with (
                patch.object(app.state, "sessions", self.sessions, create=True),
                patch("portal_storage.fetch_portal_pdf", return_value=("v2", "tag2")) as fetch,
                self.assertRaises(HTTPException) as error,
            ):
                save_document(entry.id, uuid4(), "v1")
            self.assertEqual(error.exception.status_code, 409)
            fetch.assert_called_once()
            self.assertFalse(list(Path(root).rglob("*.pdf")))
        updated = self.catalog()[OLD]
        self.assertEqual((updated.checksum, updated.etag), ("v2", "tag2"))

    def test_manual_refresh_only_loads_html_and_coalesces_repeated_requests(self):
        self.register()
        monitor = CatalogMonitor(self.sessions)
        page = Mock(content=f'<a href="{OLD}">{ORDER}</a><a href="{NEW}">Новый приказ</a>')
        with patch("main.requests.get", return_value=page) as get, patch("main.fetch_portal_pdf") as fetch:
            self.assertTrue(monitor.refresh_listing())
            self.assertTrue(monitor.refresh_listing())
            get.assert_called_once()
            fetch.assert_not_called()
        self.assertTrue(self.catalog()[NEW].available)
