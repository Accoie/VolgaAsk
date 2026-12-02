import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import requests
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from catalog_database import Base, CatalogDocument
from main import synchronize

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

        def fetch(url, *, previous):
            checksum = documents[url][1]
            if checksum is None:
                raise requests.Timeout("timeout")
            return checksum, f'"{checksum}"'

        with patch("main.requests.get", return_value=response), patch("main.fetch", side_effect=fetch):
            return synchronize(self.sessions)

    def catalog(self):
        with self.sessions() as db:
            return {doc.url: doc for doc in db.scalars(select(CatalogDocument))}

    def test_same_url_keeps_id_on_repeat_and_content_update(self):
        self.sync({OLD: (ORDER, "v1")})
        original = self.catalog()[OLD]
        self.sync({OLD: (ORDER, "v1")})
        same = self.catalog()[OLD]
        self.assertEqual((same.id, same.checksum, same.etag), (original.id, "v1", '"v1"'))
        self.sync({OLD: (ORDER, "v2")})
        self.assertEqual((self.catalog()[OLD].id, self.catalog()[OLD].checksum), (original.id, "v2"))

    def test_move_keeps_id_for_same_checksum(self):
        self.sync({OLD: (ORDER, "v1")})
        identifier = self.catalog()[OLD].id
        self.sync({NEW: ("Название изменилось", "v1")})
        self.assertEqual(self.catalog()[NEW].id, identifier)
        self.assertNotIn(OLD, self.catalog())

    def test_same_title_and_requisites_do_not_match_different_checksums(self):
        self.sync({OLD: (ORDER, "v1")})
        self.sync({NEW: (ORDER, "v2")})
        catalog = self.catalog()
        self.assertNotEqual(catalog[OLD].id, catalog[NEW].id)
        self.assertFalse(catalog[OLD].available)
        self.assertTrue(catalog[NEW].available)

    def test_same_file_can_keep_both_urls_while_present(self):
        self.sync({OLD: (ORDER, "v1")})
        identifier = self.catalog()[OLD].id
        self.sync({OLD: (ORDER, "v1"), NEW: (ORDER, "v1")})
        self.assertEqual(self.catalog()[OLD].id, identifier)
        self.assertTrue(all(doc.available for doc in self.catalog().values()))

    def test_ambiguous_match_keeps_candidates_separate(self):
        self.sync({OLD: (ORDER, "same"), NEW: (ORDER, "same")})
        previous = {doc.id for doc in self.catalog().values()}
        with self.assertLogs(level="WARNING"):
            self.sync({THIRD: (ORDER, "same")})
        catalog = self.catalog()
        self.assertNotIn(catalog[THIRD].id, previous)
        self.assertFalse(catalog[OLD].available)
        self.assertFalse(catalog[NEW].available)

    def test_portal_failure_and_pdf_error_preserve_known_metadata(self):
        self.sync({OLD: (ORDER, "v1")})
        with patch("main.requests.get", side_effect=requests.ConnectionError):
            with self.assertRaises(requests.ConnectionError):
                synchronize(self.sessions)
        self.assertTrue(self.catalog()[OLD].available)
        with self.assertLogs(level="ERROR"):
            self.assertTrue(self.sync({OLD: (ORDER, None), NEW: ("Новый приказ", None)}))
        document = self.catalog()[OLD]
        self.assertEqual((document.checksum, document.etag), ("v1", '"v1"'))
        self.assertNotIn(NEW, self.catalog())
        self.sync({NEW: ("Новый приказ", "v2")})
        self.assertFalse(self.catalog()[OLD].available)
        self.assertEqual(self.catalog()[OLD].checksum, "v1")
