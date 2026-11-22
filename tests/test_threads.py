"""Tests for Markdown study threads and the Sefirot verse memory index."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from levi_engine import db, query, sefirot
from levi_engine import api


class _FakeHandler:
    """Minimal stand-in for BaseHTTPRequestHandler, so route wiring is testable."""
    def __init__(self, path, payload=None):
        self.path = path
        self.payload = payload or {}
        self.response = None
        self.status = None

    def _send(self, obj, code=200):
        self.response = obj
        self.status = code

    def _read_json(self):
        return self.payload


class StudyThreadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / "test.db"
        self.conn = db.reset(self.path)
        query.DB_PATH = self.path
        query._conn = None
        self.studies = self.root / "studies"
        self.studies.mkdir()
        (self.studies / "README.md").write_text(
            "# How to write a study\n\nThis file is documentation, not a study.\n",
            encoding="utf-8",
        )
        self.bread = self.studies / "Bread of Life study.md"
        self.shepherd = self.studies / "Shepherd study.md"
        self.bread.write_text(
            "# Bread of Life study\n\n"
            "Opening thought: John 6:35 is the thesis.\n\n"
            "## Instances of bread across OT\n\n"
            "Bread appears in Exodus 16:4 and 1 Kings 17:6.\n\n"
            "## John 6 discourse\n\n"
            "Jesus says John 6:35, 48, 51. Also see Ps 23:1.\n\n"
            "### A deeper note\n\n"
            "This subsection stays inside the section.\n",
            encoding="utf-8",
        )
        self.shepherd.write_text(
            "# Shepherd study\n\n"
            "## The good shepherd\n\n"
            "John 10:11 and Psalms 23:1 belong together.\n\n"
            "## Bread and shepherd\n\n"
            "John 6:35 is the bridge.\n",
            encoding="utf-8",
        )

    def tearDown(self):
        if query._conn is not None:
            query._conn.close()
            query._conn = None
        self.conn.close()
        self.tmp.cleanup()

    def test_scan_builds_threads_sections_and_index(self):
        result = sefirot.scan(self.studies, conn=self.conn)
        self.assertTrue(result["ok"])
        self.assertEqual(result["files"], 2)  # README is skipped
        self.assertEqual(result["threads"], 2)
        self.assertGreater(result["refs"], 0)
        listed = sefirot.threads(conn=self.conn)
        self.assertEqual(listed["count"], 2)
        bread = next(t for t in listed["threads"] if "Bread" in t["title"])
        self.assertEqual(bread["section_count"], 2)
        self.assertGreater(bread["ref_count"], 0)
        self.assertTrue(bread["source_path"].endswith("Bread of Life study.md"))
        section = sefirot.show(bread["sections"][1]["id"], conn=self.conn)
        self.assertEqual(section["thread"]["title"], "Bread of Life study")
        self.assertIn("John.6.35", section["refs"])

    def test_mesh_anchors_shared_verse_across_studies(self):
        sefirot.scan(self.studies, conn=self.conn)
        mesh = sefirot.mesh("John 6:35", conn=self.conn)
        self.assertTrue(mesh["ok"])
        self.assertEqual(mesh["ref"], "John.6.35")
        self.assertEqual(mesh["thread_count"], 2)
        self.assertGreaterEqual(mesh["count"], 3)
        titles = {g["thread"]["title"] for g in mesh["threads"]}
        self.assertEqual(titles, {"Bread of Life study", "Shepherd study"})
        for group in mesh["threads"]:
            for section in group["sections"]:
                self.assertIn("John.6.35", section["refs"])
        bridge = sefirot.mesh("John 6:48", conn=self.conn)
        self.assertEqual(bridge["thread_count"], 1)
        self.assertTrue(bridge["occurrences"][0]["other_refs"])
        self.assertIn("John.6.35", bridge["occurrences"][0]["other_refs"])
        self.assertIn("John.6.35", bridge["threads"][0]["sections"][0]["other_refs"])
        chapter = sefirot.mesh("John 6", conn=self.conn)
        self.assertEqual(chapter["thread_count"], 2)
        empty = sefirot.mesh("Micah 6:8", conn=self.conn)
        self.assertEqual(empty["count"], 0)

    def test_mesh_combines_bible_crossrefs_and_notebook_memory(self):
        sefirot.scan(self.studies, conn=self.conn)
        self.conn.execute(
            "INSERT INTO verses(id,osis,book,chapter,verse,testament,kjv_text) "
            "VALUES('John.6.35','John.6.35','John',6,35,'NT','I am the bread of life.')"
        )
        self.conn.execute(
            "INSERT INTO cross_refs(from_id,to_id,votes,source) "
            "VALUES('John.6.35','Isaiah.49.10',31,'OpenBible')"
        )
        self.conn.execute(
            "INSERT INTO cross_refs(from_id,to_id,votes,source) "
            "VALUES('Isaiah.49.10','Revelation.7.16',27,'OpenBible')"
        )
        self.conn.commit()
        sefirot.create_node(
            "Manual bread note",
            "A notebook memory attached to John 6:35.",
            refs=["John 6:35"], kind="insight", conn=self.conn,
        )
        linked = sefirot.create_node(
            "Linked bread note",
            "A notebook memory that points at John 6:35 through Layer 2.",
            refs=[], kind="insight", conn=self.conn,
        )
        sefirot.add_link(linked["id"], to_ref="John 6:35",
                         relation="echo", conn=self.conn)
        result = sefirot.mesh("John 6:35", depth=1, conn=self.conn)
        self.assertEqual(result["primary"], "verses")
        self.assertEqual(result["verse"]["ref"], "John.6.35")
        self.assertEqual(result["verse"]["text"], "I am the bread of life.")
        self.assertEqual(result["verse"]["depth"], 0)
        self.assertTrue(any(n["title"] == "Manual bread note"
                            for n in result["verse"]["notes"]))
        self.assertTrue(any(n["title"] == "Linked bread note"
                            and n["linked_refs"] == ["John.6.35"]
                            for n in result["verse"]["notes"]))
        self.assertTrue(any(n["scope"] == "section"
                            for n in result["verse"]["notes"]))
        self.assertTrue(any(x["ref"] == "Isaiah.49.10"
                            for x in result["verse"]["cross_refs"]))
        self.assertIn("Isaiah.49.10", {v["ref"] for v in result["verses"]})
        self.assertEqual(result["edges"][0]["kind"], "bible-crossref")
        self.assertEqual(result["edges"][0]["to"], "Isaiah.49.10")
        self.assertGreaterEqual(result["note_count"], 2)
        self.assertGreaterEqual(result["graph_note_count"], 3)
        trail = sefirot.mesh("John 6:35", depth=2, conn=self.conn)
        depths = {v["ref"]: v["depth"] for v in trail["verses"]}
        self.assertEqual(depths["John.6.35"], 0)
        self.assertEqual(depths["Isaiah.49.10"], 1)
        self.assertEqual(depths["Revelation.7.16"], 2)
        self.assertTrue(any(e["from"] == "Isaiah.49.10"
                            and e["to"] == "Revelation.7.16"
                            for e in trail["edges"]))

    def test_trace_and_recall_keep_thread_context(self):
        sefirot.scan(self.studies, conn=self.conn)
        bread = next(t for t in sefirot.threads(conn=self.conn)["threads"]
                     if "Bread" in t["title"])
        traced = sefirot.trace(bread["id"], depth=3, conn=self.conn)
        self.assertEqual(traced["root"]["thread"]["title"], "Bread of Life study")
        self.assertEqual(traced["count"], 3)  # thread + two sections
        self.assertTrue(any(e.get("to_ref") == "John.6.35" for e in traced["edges"]))
        section_id = bread["sections"][1]["id"]
        section_trace = sefirot.trace(section_id, depth=1, conn=self.conn)
        self.assertEqual(section_trace["root"]["thread"]["title"], "Bread of Life study")
        recalled = sefirot.recall(ref="John 6:35", depth=1, limit=20, conn=self.conn)
        self.assertTrue(recalled["nodes"])
        self.assertTrue(any(n.get("thread", {}).get("title") == "Bread of Life study"
                            for n in recalled["nodes"]))

    def test_scan_defaults_to_configured_studies_dir(self):
        old = sefirot.STUDIES_DIR
        sefirot.STUDIES_DIR = self.studies
        try:
            result = sefirot.scan(conn=self.conn)
        finally:
            sefirot.STUDIES_DIR = old
        self.assertTrue(result["ok"])
        self.assertEqual(result["files"], 2)
        self.assertEqual(result["threads"], 2)

    def test_rescan_is_idempotent(self):
        sefirot.scan(self.studies, conn=self.conn)
        first = {
            t["title"]: [s["id"] for s in t["sections"]]
            for t in sefirot.threads(conn=self.conn)["threads"]
        }
        sefirot.scan(self.studies, conn=self.conn)
        second = {
            t["title"]: [s["id"] for s in t["sections"]]
            for t in sefirot.threads(conn=self.conn)["threads"]
        }
        self.assertEqual(first, second)
        archived = self.conn.execute(
            "SELECT COUNT(*) FROM sefirot_nodes WHERE kind='section' AND archived=1"
        ).fetchone()[0]
        self.assertEqual(archived, 0)

    def test_rescan_updates_sections_and_archives_removed_ones(self):
        sefirot.scan(self.studies, conn=self.conn)
        bread = next(t for t in sefirot.threads(conn=self.conn)["threads"]
                     if "Bread" in t["title"])
        old_section_ids = {s["id"] for s in bread["sections"]}
        self.bread.write_text(
            "# Bread of Life study\n\n"
            "A narrowed study of Exodus 16:4.\n\n"
            "## Bread in the wilderness\n\n"
            "Exodus 16:4 is the key text.\n",
            encoding="utf-8",
        )
        result = sefirot.scan(self.studies, conn=self.conn)
        self.assertTrue(result["ok"])
        bread = next(t for t in sefirot.threads(conn=self.conn)["threads"]
                     if "Bread" in t["title"])
        self.assertEqual(bread["section_count"], 1)
        new_section_ids = {s["id"] for s in bread["sections"]}
        self.assertFalse(old_section_ids & new_section_ids)
        archived = self.conn.execute(
            "SELECT COUNT(*) FROM sefirot_nodes WHERE kind='section' AND archived=1"
        ).fetchone()[0]
        self.assertGreaterEqual(archived, 2)
        self.assertEqual(sefirot.mesh("John 6:48", conn=self.conn)["count"], 0)
        self.assertEqual(sefirot.mesh("Exodus 16:4", conn=self.conn)["thread_count"], 1)

    def test_removed_study_file_is_archived_on_directory_scan(self):
        sefirot.scan(self.studies, conn=self.conn)
        self.shepherd.unlink()
        result = sefirot.scan(self.studies, conn=self.conn)
        self.assertTrue(result["ok"])
        self.assertEqual(result["archived_threads"], 1)
        titles = {t["title"] for t in sefirot.threads(conn=self.conn)["threads"]}
        self.assertNotIn("Shepherd study", titles)
        mesh = sefirot.mesh("John 6:35", conn=self.conn)
        self.assertEqual(mesh["thread_count"], 1)

    def test_export_keeps_sections_under_their_thread(self):
        sefirot.scan(self.studies, conn=self.conn)
        text = sefirot.export_markdown(conn=self.conn)
        self.assertIn("## #", text)
        self.assertIn("### Sections", text)
        self.assertIn("#### #", text)
        self.assertIn("John 6 discourse", text)
        self.assertIn("study thread(s)", text)

    def test_api_threads_mesh_and_scan_routes(self):
        sefirot.scan(self.studies, conn=self.conn)
        handler = _FakeHandler("/sefirot/threads")
        api.Handler.do_GET(handler)
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.response["count"], 2)

        handler = _FakeHandler("/sefirot/mesh?ref=John%206:35")
        api.Handler.do_GET(handler)
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.response["ref"], "John.6.35")
        self.assertEqual(handler.response["thread_count"], 2)
        self.assertIn("other_refs", handler.response["occurrences"][0])

        handler = _FakeHandler(
            "/sefirot/scan",
            {"path": str(self.studies), "archive_missing": True},
        )
        api.Handler.do_POST(handler)
        self.assertEqual(handler.status, 200)
        self.assertTrue(handler.response["ok"])
        self.assertEqual(handler.response["threads"], 2)

    def test_reference_extraction(self):
        refs, raw = sefirot.extract_refs(
            "See John 6:35, 48 and 1 Cor 13:4-7; Jn. 3:16 and Ps 23."
        )
        self.assertIn("John.6.35", refs)
        self.assertIn("John.6.48", refs)
        self.assertIn("1Corinthians.13.4", refs)
        self.assertIn("1Corinthians.13.7", refs)
        self.assertIn("John.3.16", refs)
        self.assertIn("Psalms.23", refs)
        self.assertTrue(raw["John.6.35"])
        self.assertEqual(sefirot.extract_refs("Bread 6:35 is not a citation")[0], [])

    def test_parser_keeps_subsections_inside_a_section(self):
        parsed = sefirot.parse_study_markdown(self.bread.read_text(), fallback_title="x")
        self.assertEqual(parsed["title"], "Bread of Life study")
        self.assertEqual(len(parsed["sections"]), 2)
        self.assertIn("### A deeper note", parsed["sections"][1]["body"])
        self.assertIn("John.6.35", parsed["sections"][1]["refs"])
        self.assertIn("John.6.35", parsed["refs"])

    def test_parser_handles_generated_study_metadata(self):
        generated = (
            "# [bible, levi, original-language]\n"
            "<!-- [levi, short-section] -->\n"
            "# Bread: The Staff of Life\n"
            "<!-- [bible, levi] -->\n"
            "> Study generated 2026-07-14 via Levi.\n"
            "> Verses: 2 references tracing bread.\n"
            "\n---\n\n"
            "## 1. The Curse and the Staff\n"
            "<!-- [bible, levi] -->\n"
            "**Genesis 3:19** is the key text.\n\n"
            "## Synthesis\n"
            "Bread points to John 6:35.\n"
        )
        parsed = sefirot.parse_study_markdown(generated, fallback_title="fallback")
        self.assertEqual(parsed["title"], "Bread: The Staff of Life")
        self.assertEqual(parsed["tags"], ["bible", "levi", "original-language"])
        self.assertNotIn("<!--", parsed["body"])
        self.assertNotIn("<!--", parsed["sections"][0]["body"])
        self.assertIn("Study generated", parsed["body"])
        self.assertEqual(len(parsed["sections"]), 2)
        self.assertEqual(parsed["sections"][0]["heading"], "1. The Curse and the Staff")
        self.assertIn("Genesis.3.19", parsed["sections"][0]["refs"])
        self.assertIn("John.6.35", parsed["sections"][1]["refs"])

        generated_path = self.studies / "generated.md"
        generated_path.write_text(generated, encoding="utf-8")
        sefirot.scan(self.studies, conn=self.conn)
        thread = next(t for t in sefirot.threads(conn=self.conn)["threads"]
                      if t["title"] == "Bread: The Staff of Life")
        self.assertEqual(thread["tags"], ["bible", "levi", "original-language"])
        self.assertTrue(thread["source_path"].endswith("generated.md"))
        self.assertEqual(thread["section_count"], 2)


if __name__ == "__main__":
    unittest.main()
