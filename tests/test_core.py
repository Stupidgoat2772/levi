"""Small regression tests for the CLI parser, schema, and references."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sqlite3

from levi_engine import cli, db, query, sefirot


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "test.db"
        self.conn = db.reset(self.path)
        query.DB_PATH = self.path
        query._conn = None

    def tearDown(self):
        if query._conn is not None:
            query._conn.close()
            query._conn = None
        self.conn.close()
        self.tmp.cleanup()

    def test_cli_parser_does_not_shadow_top_level(self):
        parser = cli.build_parser()
        args = parser.parse_args(["build", "--only", "sefirot"])
        self.assertEqual(args.cmd, "build")
        self.assertEqual(args.only, "sefirot")
        args = parser.parse_args(["sefirot", "export", "1", "--format", "json"])
        self.assertEqual(args.cmd, "sefirot")
        self.assertEqual(args.sefirot_cmd, "export")
        self.assertEqual(args.format, "json")

    def test_new_cli_commands_parse(self):
        parser = cli.build_parser()
        self.assertIsNone(parser.parse_args([]).cmd)
        args = parser.parse_args(["overview", "--recent", "3", "--json"])
        self.assertEqual(args.cmd, "overview")
        self.assertEqual(args.recent, 3)
        args = parser.parse_args(["backup", "--keep", "2"])
        self.assertEqual(args.cmd, "backup")
        self.assertEqual(args.keep, 2)
        args = parser.parse_args(["restore", "snapshot.db", "--yes"])
        self.assertEqual(args.cmd, "restore")
        self.assertTrue(args.yes)
        self.assertEqual(args.backup, "snapshot.db")
        args = parser.parse_args(["sefirot", "path", "one", "two", "--depth", "4"])
        self.assertEqual(args.sefirot_cmd, "path")
        self.assertEqual((args.source, args.target, args.depth), ("one", "two", 4))
        args = parser.parse_args(["sefirot", "unlink", "9"])
        self.assertEqual(args.link_id, 9)
        args = parser.parse_args(["sefirot", "review", "--limit", "4"])
        self.assertEqual(args.limit, 4)
        args = parser.parse_args(["sefirot", "scan", "studies", "--no-archive"])
        self.assertEqual(args.sefirot_cmd, "scan")
        self.assertEqual(args.path, "studies")
        self.assertTrue(args.no_archive)
        args = parser.parse_args(["sefirot", "mesh", "John 6:35", "--limit", "5"])
        self.assertEqual(args.sefirot_cmd, "mesh")
        self.assertEqual(args.ref, "John 6:35")
        self.assertEqual(args.limit, 5)
        args = parser.parse_args(["sefirot", "threads", "--limit", "3"])
        self.assertEqual(args.sefirot_cmd, "threads")
        self.assertEqual(args.limit, 3)
        args = parser.parse_args(["whoami", "--json"])
        self.assertEqual(args.cmd, "whoami")
        self.assertTrue(args.json)
        args = parser.parse_args(["user", "remember", "a note", "--ref", "John 6:35"])
        self.assertEqual(args.user_cmd, "remember")
        self.assertEqual(args.text, "a note")
        self.assertEqual(args.refs, ["John 6:35"])
        args = parser.parse_args(["user", "notebook"])
        self.assertEqual(args.user_cmd, "notebook")
        self.assertEqual(args.fn, cli.cmd_user)
        args = parser.parse_args(["sefirot", "scan", "--no-users"])
        self.assertTrue(args.no_users)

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

    def test_doctor_includes_integrity_and_notebook_index(self):
        checks = {c["check"]: c for c in query.doctor()["checks"]}
        self.assertTrue(checks["sqlite_integrity"]["ok"])
        self.assertTrue(checks["sefirot_fts"]["ok"])

    def test_overview_has_a_clear_shape(self):
        data = query.overview()
        self.assertIn("counts", data)
        self.assertIn("health", data)
        self.assertIn("next", data)
        self.assertIn("database", data)

    def test_canonical_refs_and_ranges(self):
        self.assertEqual(sefirot.canon_refs(["Genesis.1.1"]), ["Genesis.1.1"])
        self.assertEqual(sefirot.canon_refs(["Genesis 1:1-3"]),
                         ["Genesis.1.1", "Genesis.1.2", "Genesis.1.3"])
        self.assertEqual(sefirot.canon_refs(["John 1"]), ["John.1"])
        with self.assertRaises(ValueError):
            sefirot.canon_refs(["Genesis 99:1"])

    def test_schema_and_stats(self):
        s = db.stats(self.conn)
        self.assertIn("sefirot_nodes", s)
        self.assertEqual(s["sefirot_nodes"], 0)
        tables = {r[0] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
        )}
        self.assertIn("sefirot_nodes", tables)
        self.assertIn("sefirot_links", tables)
        self.assertIn("sefirot_fts", tables)

    def test_schema_migration_adds_user_scope_to_old_database(self):
        old_path = Path(self.tmp.name) / "old.db"
        old = sqlite3.connect(old_path)
        old.executescript("""
            CREATE TABLE sefirot_nodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                body TEXT DEFAULT '',
                kind TEXT DEFAULT 'insight',
                refs TEXT DEFAULT '[]',
                tags TEXT DEFAULT '[]',
                parent_id INTEGER,
                confidence TEXT DEFAULT 'exploratory',
                source TEXT DEFAULT 'levi',
                archived INTEGER DEFAULT 0,
                created TEXT DEFAULT CURRENT_TIMESTAMP,
                updated TEXT DEFAULT CURRENT_TIMESTAMP,
                meta TEXT DEFAULT '{}',
                source_path TEXT,
                source_hash TEXT
            );
        """)
        old.commit()
        old.close()
        migrated = db.connect(old_path)
        try:
            db.ensure_schema(migrated)
            columns = {row[1] for row in migrated.execute("PRAGMA table_info(sefirot_nodes)")}
            self.assertIn("user_id", columns)
            indexes = {row[1] for row in migrated.execute("PRAGMA index_list(sefirot_nodes)")}
            self.assertIn("idx_sefirot_user", indexes)
        finally:
            migrated.close()

    def test_note_round_trip(self):
        note = query.add_note("John 1:1", "A test annotation", tag="test")
        self.assertGreater(note["id"], 0)
        rows = query.list_notes(ref="John", limit=5)
        self.assertTrue(any(r["body"] == "A test annotation" for r in rows))


if __name__ == "__main__":
    unittest.main()
