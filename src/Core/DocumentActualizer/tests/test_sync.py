import unittest
from datetime import datetime
from unittest.mock import Mock, patch
from uuid import uuid4

import requests
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from catalog_database import Base, CatalogDocument, CatalogSync
from main import inspect_portal_pdf, refresh_catalog, sync_portal_catalog

OLD = "https://www.volgatech.net/old.pdf"
NEW = "https://www.volgatech.net/new.pdf"
THIRD = "https://www.volgatech.net/third.pdf"
ORDER = "Приказ № 528 от 2 июня 2022 г."


class SynchronizationTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        event.listen(self.engine, "connect", lambda db, _: db.create_function("gen_random_uuid", 0, lambda: uuid4().hex))
        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.sessions = sessionmaker(self.engine)

    def sync(self, documents):
        html = "".join(f'<a href="{url}">{title}</a>' for url, (title, _) in documents.items())
        response = Mock(content=html)

        def fetch_portal_pdf(url, *, previous):
            checksum = documents[url][1]
            if checksum is None:
                raise requests.Timeout("timeout")
            return checksum, f'"{checksum}"'

        with patch("main.requests.get", return_value=response), patch("main.fetch_portal_pdf", side_effect=fetch_portal_pdf):
            return sync_portal_catalog(self.sessions)

    def catalog(self):
        with self.sessions() as db:
            return {doc.url: doc for doc in db.scalars(select(CatalogDocument))}

    def test_same_url_keeps_metadata_on_repeat(self):
        # Arrange
        self.sync({OLD: (ORDER, "v1")})
        original = self.catalog()[OLD]

        # Act
        self.sync({OLD: (ORDER, "v1")})

        # Assert
        unchanged = self.catalog()[OLD]
        self.assertEqual((unchanged.id, unchanged.checksum, unchanged.etag), (original.id, "v1", '"v1"'))

    def test_same_url_keeps_id_on_content_update(self):
        # Arrange
        self.sync({OLD: (ORDER, "v1")})
        original = self.catalog()[OLD]

        # Act
        self.sync({OLD: (ORDER, "v2")})

        # Assert
        updated = self.catalog()[OLD]
        self.assertEqual((updated.id, updated.checksum), (original.id, "v2"))

    def test_move_keeps_id_for_same_checksum(self):
        # Arrange
        self.sync({OLD: (ORDER, "v1")})
        original_id = self.catalog()[OLD].id

        # Act
        self.sync({NEW: ("Название изменилось", "v1")})

        # Assert
        catalog = self.catalog()
        self.assertEqual(catalog[NEW].id, original_id)
        self.assertNotIn(OLD, catalog)

    def test_same_title_does_not_match_different_checksums(self):
        # Arrange
        self.sync({OLD: (ORDER, "v1")})

        # Act
        self.sync({NEW: (ORDER, "v2")})

        # Assert
        catalog = self.catalog()
        self.assertNotEqual(catalog[OLD].id, catalog[NEW].id)
        self.assertFalse(catalog[OLD].available)
        self.assertTrue(catalog[NEW].available)

    def test_same_file_can_keep_both_urls_while_present(self):
        # Arrange
        self.sync({OLD: (ORDER, "v1")})
        original_id = self.catalog()[OLD].id

        # Act
        self.sync({OLD: (ORDER, "v1"), NEW: (ORDER, "v1")})

        # Assert
        catalog = self.catalog()
        self.assertEqual(set(catalog), {OLD, NEW})
        self.assertEqual(catalog[OLD].id, original_id)
        self.assertTrue(all(document.available for document in catalog.values()))

    def test_ambiguous_match_keeps_candidates_separate(self):
        # Arrange
        self.sync({OLD: (ORDER, "same"), NEW: (ORDER, "same")})
        previous_ids = {document.id for document in self.catalog().values()}

        # Act & Assert
        with self.assertLogs(level="WARNING"):
            self.sync({THIRD: (ORDER, "same")})

        # Assert
        catalog = self.catalog()
        self.assertNotIn(catalog[THIRD].id, previous_ids)
        self.assertFalse(catalog[OLD].available)
        self.assertFalse(catalog[NEW].available)

    def test_empty_listing_preserves_catalog_and_last_success_until_recovery(self):
        self.sync({OLD: (ORDER, "v1")})
        original = self.catalog()[OLD]
        last_success = datetime(2020, 1, 1)
        with self.sessions.begin() as db:
            db.add(CatalogSync(id=True, refreshed=last_success))

        with patch("main.requests.get", return_value=Mock(content="<html></html>")), self.assertLogs(level="ERROR"):
            refresh_catalog(self.sessions)

        self.assertTrue(self.catalog()[OLD].available)
        with self.sessions() as db:
            status = db.get(CatalogSync, True)
            self.assertEqual(status.refreshed, last_success)
            self.assertTrue(status.error)

        page = Mock(content=f'<a href="{OLD}">{ORDER}</a>')
        with patch("main.requests.get", return_value=page), patch("main.fetch_portal_pdf", return_value=("v2", None)):
            refresh_catalog(self.sessions)

        with self.sessions() as db:
            status = db.get(CatalogSync, True)
            self.assertIsNone(status.error)
            self.assertGreater(status.refreshed, last_success)
        self.assertEqual(self.catalog()[OLD].id, original.id)

    def test_portal_failure_keeps_document_available(self):
        # Arrange
        self.sync({OLD: (ORDER, "v1")})

        # Act & Assert
        with patch("main.requests.get", side_effect=requests.ConnectionError):
            with self.assertRaises(requests.ConnectionError):
                sync_portal_catalog(self.sessions)

        # Assert
        self.assertTrue(self.catalog()[OLD].available)

    def test_pdf_errors_keep_known_metadata_without_adding_unreadable_pdf(self):
        # Arrange
        self.sync({OLD: (ORDER, "v1")})

        # Act & Assert
        with self.assertLogs(level="ERROR"):
            warning = self.sync({OLD: (ORDER, None), NEW: ("Новый приказ", None)})

        # Assert
        catalog = self.catalog()
        self.assertIn("old.pdf", warning)
        self.assertIn("new.pdf", warning)
        self.assertEqual((catalog[OLD].checksum, catalog[OLD].etag), ("v1", '"v1"'))
        self.assertNotIn(NEW, catalog)

    def test_timeout_retries_with_previous_version(self):
        previous = ("v1", '"v1"')
        with patch("main.fetch_portal_pdf", side_effect=[requests.Timeout(), previous]) as fetch:
            result = inspect_portal_pdf(OLD, ORDER, "old.pdf", previous)

        self.assertEqual(fetch.call_count, 2)
        fetch.assert_called_with(OLD, previous=previous)
        self.assertEqual(result.checksum, "v1")

    def test_successful_refresh_keeps_metadata_for_missing_document(self):
        # Arrange
        self.sync({OLD: (ORDER, "v1")})

        # Act
        self.sync({NEW: ("Новый приказ", "v2")})

        # Assert
        missing_document = self.catalog()[OLD]
        self.assertFalse(missing_document.available)
        self.assertEqual(missing_document.checksum, "v1")
