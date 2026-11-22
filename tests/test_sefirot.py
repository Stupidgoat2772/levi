"""Tests for the Sefirot notebook graph.

Run from the repo root:
    python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from levi_engine import db, query, sefirot


class SefirotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "test.db"
        self.conn = db.reset(self.path)
        query.DB_PATH = self.path
        query._conn = None
        self.conn.execute(
            "INSERT INTO verses(id,osis,book,chapter,verse,testament,lang,kjv_text,hebrew) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            ("Genesis.1.1", "Gen.1.1", "Genesis", 1, 1, "OT", "heb",
             "In the beginning God created the heaven and the earth.",
             "בְּרֵאשִׁית בָּרָא אֱלֹהִים"),
        )
        self.conn.commit()
        sefirot.seed_defaults(self.conn)

    def tearDown(self):
        if query._conn is not None:
            query._conn.close()
            query._conn = None
        self.conn.close()
        self.tmp.cleanup()

    def test_seed_is_present_and_marked(self):
        s = sefirot.stats()
        self.assertGreaterEqual(s["nodes"], 8)
        self.assertGreater(s["ref_links"], 0)
        self.assertGreater(s["node_links"], 0)
        note = sefirot.show("logos-creation-and-incarnation")
        self.assertEqual(note["source"], "seed")
        self.assertTrue(note["meta"].get("seed"))
        self.assertIn("Genesis.1.1", note["refs"])

    def test_recall_text_and_ref(self):
        text = sefirot.recall("Logos", depth=1)
        ids = {n["id"] for n in text["nodes"]}
        self.assertTrue(ids)
        self.assertTrue(any("logos" in n["slug"] for n in text["nodes"]))
        by_ref = sefirot.recall(ref="John 1:1")
        self.assertTrue(by_ref["nodes"])
        self.assertTrue(any("John.1.1" in n["refs"] for n in by_ref["nodes"]))
        linked_only = sefirot.create_node(
            title="Linked-only recall test",
            body="This note points at the verse through Layer 2.",
            refs=[], kind="insight",
        )
        sefirot.add_link(linked_only["id"], to_ref="John 1:1", relation="echo")
        by_link = sefirot.recall(ref="John 1:1", limit=100)
        self.assertIn(linked_only["id"], {n["id"] for n in by_link["nodes"]})

    def test_recall_expands_through_links(self):
        result = sefirot.recall("Logos", depth=2, limit=20)
        self.assertGreater(result["count"], 1)
        self.assertTrue(any(n["depth"] > 0 for n in result["nodes"]))
        self.assertTrue(result["paths"])

    def test_create_add_link_and_trace(self):
        child = sefirot.create_node(
            title="A test note", body="A note made in a test.",
            refs=["John 1:1"], tags=["test", "john"], kind="insight",
        )
        self.assertEqual(child["refs"], ["John.1.1"])
        linked = sefirot.add_link(
            child["id"], to_ref="John 1:1", relation="anchor",
            note="A personal anchor link.",
        )
        self.assertEqual(linked["to_ref"], "John.1.1")
        parent = sefirot.create_node(
            title="A parent note", body="Root of the test tree.",
            refs=["Genesis 1:1"], tags=["test"], kind="method",
        )
        sefirot.update_node(child["id"], parent_id=parent["id"])
        sefirot.add_link(parent["id"], to_node=child["id"], relation="method")
        traced = sefirot.trace(parent["id"], depth=3)
        ids = {n["id"] for n in traced["nodes"]}
        self.assertIn(parent["id"], ids)
        self.assertIn(child["id"], ids)
        self.assertTrue(any(e.get("to_ref") == "John.1.1" for e in traced["edges"]))
        shown = sefirot.show(child["id"])
        self.assertEqual(shown["parent"]["id"], parent["id"])
        self.assertTrue(shown["backlinks"])
        path = sefirot.find_path(parent["id"], child["id"], max_depth=3)
        self.assertTrue(path["ok"])
        self.assertEqual(path["path"], [parent["id"], child["id"]])

    def test_find_path_and_unlink(self):
        path = sefirot.find_path("logos-creation-and-incarnation",
                                 "tyre-and-babylon-trade-lament", max_depth=6)
        self.assertTrue(path["ok"])
        self.assertEqual(path["length"], 2)
        self.assertEqual(path["labels"][0], "Logos: creation, wisdom, and incarnation")
        note = sefirot.show("logos-creation-and-incarnation")
        link_id = note["links"][0]["id"]
        deleted = sefirot.unlink(link_id)
        self.assertEqual(deleted["deleted"], link_id)
        with self.assertRaises(ValueError):
            sefirot.unlink(link_id)

    def test_review_queue_is_marked_and_ordered(self):
        result = sefirot.review(limit=4)
        self.assertTrue(result["notes"])
        self.assertTrue(result["hint"])
        first = result["notes"][0]
        self.assertIn("review_why", first)
        self.assertIn("seed", first["source"])
        self.assertLessEqual(len(result["notes"]), 4)

    def test_markdown_export_is_readable(self):
        whole = sefirot.export_markdown()
        self.assertIn("# Sefirot notebook", whole)
        self.assertIn("Logos: creation, wisdom, and incarnation", whole)
        self.assertIn("### Personal cross-references", whole)
        one = sefirot.export_markdown("logos-creation-and-incarnation")
        self.assertIn("#3 Logos", one)

    def test_context_markdown_is_quiet_by_default(self):
        quiet = query.context_markdown("Genesis 1:1")
        detailed = query.context_markdown("Genesis 1:1", full=True)
        self.assertIn("Glosses only", quiet)
        self.assertNotIn("Glosses only", detailed)
        self.assertIn("Sefirot", quiet)
        self.assertIn("Sefirot", detailed)

    def test_link_requires_exactly_one_target(self):
        n = sefirot.create_node(title="Link validation", refs=["Genesis 1:1"])
        with self.assertRaises(ValueError):
            sefirot.add_link(n["id"])
        with self.assertRaises(ValueError):
            sefirot.add_link(n["id"], to_node=n["id"], to_ref="Genesis 1:1")

    def test_context_includes_notebook(self):
        ctx = query.context("Genesis 1:1")
        self.assertIn("sefirot", ctx)
        self.assertTrue(ctx["sefirot"]["nodes"])
        md = query.context_markdown("Genesis 1:1")
        self.assertIn("Sefirot", md)

    def test_doctor_core_checks(self):
        result = query.doctor()
        checks = {c["check"]: c for c in result["checks"]}
        self.assertTrue(checks["database"]["ok"])
        self.assertTrue(checks["sefirot_notes"]["ok"])
        self.assertFalse(checks["verses"]["ok"])  # test DB has only one verse


if __name__ == "__main__":
    unittest.main()
