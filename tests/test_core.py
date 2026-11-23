"""Small regression tests for the CLI parser, schema, and references."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sqlite3

from levi_engine import cli, db, query


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "test.db"
        self.conn = db.reset(self.path)
        query.DB_PATH = self.path
        query._tls.conn = None

    def tearDown(self):
        if getattr(query._tls, "conn", None) is not None:
            query._tls.conn.close()
            query._tls.conn = None
        self.conn.close()
        self.tmp.cleanup()

    def test_backup_creates_checked_copy(self):
        out = Path(self.tmp.name) / "backups"
        result = db.backup(self.path, dest_dir=out, keep=2)
        self.assertTrue(result["ok"])
        self.assertEqual(result["quick_check"], "ok")
        self.assertTrue(Path(result["path"]).exists())
        self.assertGreater(result["size_mb"], 0)

    def test_backup_defaults_to_data_backups(self):
        original = db.DB_DIR
        db.DB_DIR = Path(self.tmp.name) / "data" / "db"
        try:
            result = db.backup(self.path, keep=1)
        finally:
            db.DB_DIR = original
        expected = Path(self.tmp.name) / "data" / "backups"
        self.assertEqual(Path(result["path"]).parent, expected)
        self.assertTrue(Path(result["path"]).exists())

    def test_restore_replaces_database_and_keeps_safety_copy(self):
        source = Path(self.tmp.name) / "source.db"
        target = Path(self.tmp.name) / "target.db"
        source_conn = db.reset(source)
        source_conn.execute("INSERT INTO notes(ref,tag,body) VALUES(?,?,?)",
                            ("John 1:1", "kept", "from the snapshot"))
        source_conn.commit()
        source_conn.close()
        snapshot = db.backup(source, dest_dir=Path(self.tmp.name) / "source-backups", keep=1)
        target_conn = db.reset(target)
        target_conn.execute("INSERT INTO notes(ref,tag,body) VALUES(?,?,?)",
                            ("Genesis 1:1", "old", "should disappear"))
        target_conn.commit()
        target_conn.close()
        result = db.restore(snapshot["path"], db_path=target,
                            safety_dir=Path(self.tmp.name) / "safety", keep=1)
        self.assertTrue(result["ok"])
        self.assertTrue(Path(result["safety_backup"]["path"]).exists())
        restored = sqlite3.connect(str(target))
        try:
            rows = restored.execute("SELECT tag,body FROM notes").fetchall()
        finally:
            restored.close()
        self.assertEqual(rows, [("kept", "from the snapshot")])

    def test_overview_has_a_clear_shape(self):
        data = query.overview()
        self.assertIn("counts", data)
        self.assertIn("health", data)
        self.assertIn("next", data)
        self.assertIn("database", data)

    def test_note_round_trip(self):
        note = query.add_note("John 1:1", "A test annotation", tag="test")
        self.assertGreater(note["id"], 0)
        rows = query.list_notes(ref="John", limit=5)
        self.assertTrue(any(r["body"] == "A test annotation" for r in rows))


if __name__ == "__main__":
    unittest.main()
