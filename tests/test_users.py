"""Tests for local user identity, personal notebooks, and Sefirot scoping."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from levi_engine import api, db, query, sefirot, users


class _FakeHandler:
    def __init__(self, path, payload=None, headers=None):
        self.path = path
        self.payload = payload or {}
        self.headers = headers or {}
        self.response = None
        self.status = None

    def _send(self, obj, code=200):
        self.response = obj
        self.status = code

    def _read_json(self):
        return self.payload


class UserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "test.db"
        self.conn = db.reset(self.db_path)
        query.DB_PATH = self.db_path
        query._conn = None

        self.old_users_path = users.USERS_PATH
        self.old_user_dir = users.USER_DIR
        self.old_default = users.DEFAULT_USER_ID
        self.old_studies = sefirot.STUDIES_DIR
        users.USERS_PATH = self.root / "users.json"
        users.USER_DIR = self.root / "users"
        users.DEFAULT_USER_ID = "damian"
        sefirot.STUDIES_DIR = self.root / "studies"
        sefirot.STUDIES_DIR.mkdir()
        users.USER_DIR.mkdir()
        self.registry = {
            "version": 1,
            "default_user": "damian",
            "users": {
                "damian": {
                    "id": "damian",
                    "display_name": "Damian",
                    "aliases": ["me"],
                    "notebook": str(users.USER_DIR / "damian.md"),
                    "role": "owner",
                    "active": True,
                    # A secret in the table must never appear in identity output.
                    "api_key": "should-not-leak",
                },
                "ada": {
                    "id": "ada",
                    "display_name": "Ada",
                    "notebook": str(users.USER_DIR / "ada.md"),
                    "role": "reader",
                    "active": True,
                },
            },
        }
        users.USERS_PATH.write_text(json.dumps(self.registry), encoding="utf-8")
        (users.USER_DIR / "damian.md").write_text(
            "# Damian — user notebook\n\n"
            "## Personal context\n\n"
            "Damian is walking through John 6:35.\n\n"
            "## Study history\n\n"
            "### 2026-10-23 — Bread\n\n"
            "We discussed John 6:35 and Exodus 16:4.\n",
            encoding="utf-8",
        )
        (users.USER_DIR / "ada.md").write_text(
            "# Ada — user notebook\n\n"
            "## Personal context\n\n"
            "Ada studies Romans 8:28.\n",
            encoding="utf-8",
        )

    def tearDown(self):
        users.USERS_PATH = self.old_users_path
        users.USER_DIR = self.old_user_dir
        users.DEFAULT_USER_ID = self.old_default
        sefirot.STUDIES_DIR = self.old_studies
        if query._conn is not None:
            query._conn.close()
            query._conn = None
        self.conn.close()
        self.tmp.cleanup()

    def test_identity_precedence_and_no_secret(self):
        default = users.resolve_user(environ={}, os_user="unregistered")
        self.assertEqual(default["id"], "damian")
        self.assertEqual(default["resolved_by"], "default")
        self.assertNotIn("api_key", default)

        from_env = users.resolve_user(environ={"LEVI_USER": "ada"}, os_user="damian")
        self.assertEqual(from_env["id"], "ada")
        self.assertEqual(from_env["resolved_by"], "env")

        from_os = users.resolve_user(environ={"USER": "ada"}, os_user=None)
        self.assertEqual(from_os["id"], "ada")
        self.assertEqual(from_os["resolved_by"], "os")

        explicit = users.resolve_user(explicit="ME", environ={}, os_user="ada")
        self.assertEqual(explicit["id"], "damian")
        self.assertEqual(explicit["resolved_by"], "explicit")

        with self.assertRaises(users.UserError):
            users.resolve_user(explicit="nobody", strict=True)

        fallback = users.resolve_user(environ={"LEVI_USER": "nobody"}, os_user="unregistered")
        self.assertEqual(fallback["id"], "damian")
        self.assertIn("warning", fallback)

    def test_notebook_scan_and_user_scoping(self):
        scan = sefirot.scan_user_notebooks(conn=self.conn)
        self.assertTrue(scan["ok"])
        self.assertEqual(scan["threads"], 2)
        self.assertGreaterEqual(scan["refs"], 3)

        mesh_damian = sefirot.mesh("John 6:35", depth=0, conn=self.conn, user_id="damian")
        self.assertTrue(mesh_damian["ok"])
        self.assertTrue(mesh_damian["verses"][0]["notes"])
        self.assertEqual(mesh_damian["verses"][0]["notes"][0]["user_id"], "damian")

        mesh_ada = sefirot.mesh("John 6:35", depth=0, conn=self.conn, user_id="ada")
        self.assertTrue(mesh_ada["ok"])
        self.assertEqual(mesh_ada["verses"][0]["notes"], [])

        threads_damian = sefirot.threads(conn=self.conn, user_id="damian")["threads"]
        self.assertIn("damian", {t.get("user_id") for t in threads_damian})
        self.assertNotIn("ada", {t.get("user_id") for t in threads_damian})

        recall_ada = sefirot.recall(text="Damian", conn=self.conn, user_id="ada")
        self.assertEqual(recall_ada["nodes"], [])

        recall_damian = sefirot.recall(ref="John 6:35", conn=self.conn, user_id="damian")
        self.assertTrue(recall_damian["nodes"])
        self.assertEqual(recall_damian["nodes"][0]["user_id"], "damian")

    def test_user_created_notes_are_scoped(self):
        damian = sefirot.create_node(
            "Damian private note", body="Damian's own observation on John 6:35.",
            refs=["John 6:35"], user_id="damian", conn=self.conn,
        )
        ada = sefirot.create_node(
            "Ada private note", body="Ada's own zephyr observation on Romans 8:28.",
            refs=["Romans 8:28"], user_id="ada", conn=self.conn,
        )
        self.assertEqual(damian["user_id"], "damian")
        self.assertIsNone(sefirot.show(ada["id"], conn=self.conn, user_id="damian"))
        self.assertIsNone(sefirot.show(damian["id"], conn=self.conn, user_id="ada"))

        listed = sefirot.list_nodes(conn=self.conn, user_id="damian")
        ids = {n["id"] for n in listed}
        self.assertIn(damian["id"], ids)
        self.assertNotIn(ada["id"], ids)

        recalled = sefirot.recall(text="zephyr", conn=self.conn, user_id="damian")
        self.assertEqual(recalled["nodes"], [])
        with self.assertRaises(ValueError):
            sefirot.update_node(damian["id"], body="tampered", user_id="ada",
                                conn=self.conn)
        with self.assertRaises(ValueError):
            sefirot.archive_node(damian["id"], user_id="ada", conn=self.conn)

        mesh = sefirot.mesh("John 6:35", depth=0, conn=self.conn, user_id="damian")
        note_ids = {n["node_id"] for n in mesh["verses"][0]["notes"]}
        self.assertIn(damian["id"], note_ids)
        mesh_ada = sefirot.mesh("John 6:35", depth=0, conn=self.conn, user_id="ada")
        self.assertNotIn(damian["id"], {n["node_id"] for n in mesh_ada["verses"][0]["notes"]})

    def test_api_trusted_header_requires_opt_in(self):
        handler = _FakeHandler("/whoami", headers={"X-Levi-User": "ada"})
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LEVI_TRUST_USER_HEADER", None)
            api.Handler.do_GET(handler)
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.response["user"]["id"], "damian")

        handler = _FakeHandler("/whoami", headers={"X-Levi-User": "ada"})
        with mock.patch.dict(os.environ, {"LEVI_TRUST_USER_HEADER": "1"}):
            api.Handler.do_GET(handler)
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.response["user"]["id"], "ada")

        handler = _FakeHandler("/whoami", headers={"X-Levi-User": "nobody"})
        with mock.patch.dict(os.environ, {"LEVI_TRUST_USER_HEADER": "1"}):
            api.Handler.do_GET(handler)
        self.assertEqual(handler.status, 400)
        self.assertIn("not in the registry", handler.response["error"])

    def test_remember_appends_section_and_reindexes(self):
        first = users.remember(
            "damian", "Damian confirmed the bread discourse study.",
            section="Study history", title="Bread discourse",
            refs=["John 6:35"], tags=["bible"], conn=self.conn,
        )
        self.assertTrue(first["ok"])
        text = Path(first["path"]).read_text(encoding="utf-8")
        self.assertEqual(text.count("## Study history"), 1)
        self.assertIn("### ", text)
        self.assertIn("John 6:35", text)
        self.assertEqual(first["scan"]["source"], "user")
        self.assertEqual(first["scan"]["user_id"], "damian")

        users.remember(
            "damian", "A second entry.\n\n## Not a new section",
            section="Study history", title="Second", conn=self.conn,
        )
        text = Path(first["path"]).read_text(encoding="utf-8")
        self.assertEqual(text.count("## Study history"), 1)
        self.assertIn("### Not a new section", text)

        mesh = sefirot.mesh("John 6:35", depth=0, conn=self.conn, user_id="damian")
        self.assertGreaterEqual(mesh["graph_note_count"], 1)

    def test_scan_include_users_and_api_whoami(self):
        study = sefirot.STUDIES_DIR / "Shared.md"
        study.write_text(
            "# Shared study\n\n## One\n\nJohn 6:35 is shared.\n", encoding="utf-8"
        )
        result = sefirot.scan(sefirot.STUDIES_DIR, include_users=True, conn=self.conn)
        self.assertTrue(result["ok"])
        self.assertEqual(result["study_files"], 1)
        self.assertEqual(result["user_files"], 2)

        handler = _FakeHandler("/whoami")
        api.Handler.do_GET(handler)
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.response["user"]["id"], "damian")
        self.assertNotIn("api_key", handler.response["user"])

        handler = _FakeHandler(
            "/user/remember",
            {"text": "Damian asked to remember this.", "section": "Study history",
             "refs": ["Romans 8:28"]},
        )
        api.Handler.do_POST(handler)
        self.assertEqual(handler.status, 201)
        self.assertTrue(handler.response["ok"])
        self.assertEqual(handler.response["user_id"], "damian")

        handler = _FakeHandler("/user/notebook")
        api.Handler.do_GET(handler)
        self.assertEqual(handler.status, 200)
        self.assertIn("Damian", handler.response["text"])


if __name__ == "__main__":
    unittest.main()
