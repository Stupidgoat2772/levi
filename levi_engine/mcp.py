#!/usr/bin/env python3
"""Levi MCP server — newline-delimited JSON-RPC 2.0 over stdio.

No third-party dependencies. Add to an MCP client as:
  command: /path/to/levi
  args: ["mcp"]
"""
from __future__ import annotations

import json
import sys
import traceback

from . import __version__, query, users

INSTRUCTIONS = (
    "Levi is a local Bible-study evidence engine. At the start of a session call levi_whoami "
    "and read the current user's notebook with levi_user_notebook. Identity is resolved by the "
    "local backend from the OS, LEVI_USER, or the registry default; never ask for or accept a "
    "password, API key, or session token in the model context. "
    "Start with levi_context for a passage, then use levi_interlinear, levi_language, "
    "levi_crossref, and levi_commentary as needed. Keep the layers separate: what the text "
    "says, what the original language adds, what ancient witnesses show, what historical "
    "context suggests, what interpreters said, and what Levi personally noted. Never invent "
    "citations. Label reconstruction, translation, and uncertainty. Use levi_sefirot_recall "
    "before answering from study memory. The verse reference is the signal: levi_sefirot_mesh "
    "returns the verse text, every notebook memory anchored or personally linked to it, and "
    "ranked Bible cross-references to neighboring verses. Study threads and ## sections are "
    "only labels for where a memory lives, not matching keys. Follow `cross_refs` with the "
    "`depth` argument when the user wants a trail. The user notebook is personal context, not "
    "doctrine; record only what the user confirms, and use levi_user_remember only when the "
    "user asks or agrees. Do not scan, create, link, or archive Sefirot entries unless the user "
    "asks; recall and mesh are read-only. Seed notes are examples, not doctrine. Use "
    "levi_overview for a first look and levi_doctor if a tool fails. Run levi_backup only when "
    "the user asks; restore is intentionally not a tool. "
    "Memory discipline: after output, ALWAYS append durable signal to the Engram "
    "(`data/engram/Engram.md`, via `scripts/engram.py append` — auto-dated, #tags, [[wikilinks]]); "
    "run `scripts/engram.py parse` only when the chunk-relata graph is needed, and never read "
    "the whole Engram — use `scripts/engram.py tail N` or grep."
)


def _instructions() -> str:
    """Name the current user at session start without exposing a secret."""
    try:
        current = users.resolve_user()
        identity = (
            f"Current local user: {current['display_name']} (id={current['id']}; "
            f"resolved_by={current['resolved_by']}). "
            f"Notebook: {current['notebook_rel']}. "
        )
        if current.get("warning"):
            identity += f"Identity warning: {current['warning']} "
    except Exception as exc:
        identity = f"Current user could not be resolved: {exc}. "
    return identity + INSTRUCTIONS

PROMPTS = [
    {
        "name": "study_passage",
        "description": "Study one passage in layers using Levi's evidence channels.",
        "arguments": [
            {"name": "ref", "description": "Bible reference, e.g. 'John 1:1'", "required": True},
            {"name": "question", "description": "Optional question to keep in view", "required": False},
        ],
    },
    {
        "name": "recall_notebook",
        "description": "Recall what Levi already studied, then retrace the relevant notes.",
        "arguments": [
            {"name": "query", "description": "Topic, phrase, or question", "required": True},
        ],
    },
]

TOOLS = [
    {
        "name": "levi_whoami",
        "description": "Resolve the current local user server-side. Returns the display name, user id, how identity was resolved, and the personal notebook path. No key, password, or token is read or returned.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "levi_user_notebook",
        "description": "Read the current user's personal Markdown notebook. It contains personal context and the study history that the user and Levi walked through together. Sections are indexed into Sefirot; scripture references become verse anchors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_markdown": {"type": "boolean", "default": True,
                                     "description": "Include the full notebook text"},
            },
        },
    },
    {
        "name": "levi_user_remember",
        "description": "Append one dated entry to the current user's notebook and immediately re-index it into Sefirot. Use only when the user asks to remember something or confirms a personal detail. Never record unconfirmed sensitive information.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "What to remember, in the user's terms"},
                "section": {"type": "string", "default": "Personal context"},
                "title": {"type": "string"},
                "refs": {"type": "array", "items": {"type": "string"},
                         "description": "Optional scripture anchors, e.g. ['John 6:35']"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["text"],
        },
    },
    {
        "name": "levi_verse",
        "description": "Get a Bible verse with every translation, original-language tokens, Strong's codes, morphology, glosses, language tags, cross-references, topics, and book context.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string", "description": "Reference, e.g. 'John 3:16' or 'Rom 8:28-30'"},
                "translations": {"type": "array", "items": {"type": "string"}, "description": "Optional translation codes (KJV, ASV, NHEB, YLT, Darby, BBE, Vulgate)"},
            },
            "required": ["ref"],
        },
    },
    {
        "name": "levi_interlinear",
        "description": "Word-by-word interlinear for a verse range: surface form, transliteration, Strong's, morphology, gloss, lexicon definition, semantic domains, and Aramaic bridge.",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": {"type": "string"}},
            "required": ["ref"],
        },
    },
    {
        "name": "levi_search",
        "description": "Full-text search across KJV, Hebrew, Greek, and lexical glosses. Supports testament/book filters and alternate translations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 20},
                "testament": {"type": "string", "enum": ["OT", "NT"]},
                "book": {"type": "string"},
                "translation": {"type": "string"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "levi_word",
        "description": "Look up a Hebrew/Greek word by Strong's number or lemma. Returns lexicon entries (Strong's, TBESH/TBESG, SDBH, LSJ), semantic domains, and occurrences.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Strong's code (H7307, G3056) or lemma"},
                "limit": {"type": "integer", "default": 30},
            },
            "required": ["query"],
        },
    },
    {
        "name": "levi_crossref",
        "description": "Cross-references for a verse, ranked by OpenBible community votes, with the linked verse text.",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": {"type": "string"}, "limit": {"type": "integer", "default": 30}, "min_votes": {"type": "integer", "default": 0}},
            "required": ["ref"],
        },
    },
    {
        "name": "levi_context",
        "description": "Layered study page for a verse: book context, translations, original-language glosses, language tags, LXX, ancient versions, cross-references, topics, commentary, and related Sefirot notes. Quiet Markdown by default; set full=true for lexical definitions and more commentary, or format=json for structured data.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string"},
                "full": {"type": "boolean", "default": False},
                "format": {"type": "string", "enum": ["markdown", "json"], "default": "markdown"},
            },
            "required": ["ref"],
        },
    },
    {
        "name": "levi_language",
        "description": "Language profile for a verse: Hebrew/Aramaic/Greek tags, mixed-language notes, and token-level language data. Use for Daniel, Ezra, and Semitic words in the Gospels.",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": {"type": "string"}},
            "required": ["ref"],
        },
    },
    {
        "name": "levi_commentary",
        "description": "Public-domain commentary for a verse (Calvin, F. B. Meyer). Sefaria commentary can be fetched separately.",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": {"type": "string"}, "limit": {"type": "integer", "default": 20}},
            "required": ["ref"],
        },
    },
    {
        "name": "levi_topic",
        "description": "Search Nave's Topical Bible and Torrey's Topical Textbook, or get topics for a verse.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "verse": {"type": "string"}, "limit": {"type": "integer", "default": 30}},
        },
    },
    {
        "name": "levi_chunks",
        "description": "Original-language chunks for a verse or chapter: sof pasuq for Hebrew/Aramaic, Greek clause/period for the New Testament.",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": {"type": "string"}},
            "required": ["ref"],
        },
    },
    {
        "name": "levi_purpose",
        "description": "Language purpose/register for a verse or chapter: liturgical, official, common, or trade/administration, plus language and period.",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": {"type": "string"}},
            "required": ["ref"],
        },
    },
    {
        "name": "levi_book_overlap",
        "description": "Books that overlap with a given book by shared cross-references, ranked by connection strength.",
        "inputSchema": {
            "type": "object",
            "properties": {"book": {"type": "string"}, "limit": {"type": "integer", "default": 15}},
            "required": ["book"],
        },
    },
    {
        "name": "levi_character",
        "description": "Search biblical characters/prosopography from TIPNR: name, Strong's code, description, and references.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 20}},
            "required": ["query"],
        },
    },
    {
        "name": "levi_ancient_versions",
        "description": "Peshitta (Syriac) and Targum (Aramaic) readings for a verse, aligned to the canonical verse ID.",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": {"type": "string"}},
            "required": ["ref"],
        },
    },
    {
        "name": "levi_sefaria",
        "description": "Fetch and cache Jewish commentary (Rashi, Ibn Ezra, Ramban) from Sefaria for a Tanakh verse. Requires network on first use.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string"},
                "commentators": {"type": "array", "items": {"type": "string",
                    "enum": ["rashi", "ibn_ezra", "ramban"]}},
                "refresh": {"type": "boolean", "default": False},
            },
            "required": ["ref"],
        },
    },
    {
        "name": "levi_notes",
        "description": "List user notes/annotations, optionally filtered by reference.",
        "inputSchema": {
            "type": "object",
            "properties": {"ref": {"type": "string"}, "limit": {"type": "integer", "default": 50}},
        },
    },
    {
        "name": "levi_sefirot_recall",
        "description": "Search Levi's Sefirot study notebook and study threads, then expand through personal cross-reference links. A study thread is one Markdown study session; its sections are ## subheadings. Returns retraceable paths.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Notebook search text (title/body/tags)"},
                "ref": {"type": "string", "description": "Optional scripture anchor, e.g. 'John 1:1'"},
                "depth": {"type": "integer", "default": 1, "description": "How many link hops to expand (0-5)"},
                "limit": {"type": "integer", "default": 20},
                "kind": {"type": "string"},
                "tag": {"type": "string"},
            },
        },
    },
    {
        "name": "levi_sefirot_scan",
        "description": "Index Markdown study sessions into Sefirot. One file is one thread; each ## heading is a section; scripture references are extracted automatically. This writes to the local database. Only call when the user asks to update/index studies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File or folder; default data/studies/"},
                "archive_missing": {"type": "boolean", "default": True,
                                    "description": "Archive threads whose source files are gone"},
                "include_users": {"type": "boolean", "default": True,
                                  "description": "Also re-index registered user notebooks"},
            },
        },
    },
    {
        "name": "levi_sefirot_threads",
        "description": "List study threads (one per Markdown study session) with their section and indexed-reference counts.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 50}},
        },
    },
    {
        "name": "levi_sefirot_mesh",
        "description": "Trace a Bible verse through the verse graph: its text, every notebook memory anchored or personally linked to it, and ranked Bible cross-references to neighboring verses. Study sections and thread names are labels for where a memory lives, not the matching key. Read-only.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref": {"type": "string", "description": "Bible reference, e.g. 'John 6:35'"},
                "limit": {"type": "integer", "default": 100},
                "depth": {"type": "integer", "default": 1,
                          "description": "Follow Bible cross-references this many steps (0-3)"},
            },
            "required": ["ref"],
        },
    },
    {
        "name": "levi_sefirot_trace",
        "description": "Retrace a Sefirot note's engram tree: its outgoing cross-references, linked notes, child notes, and scripture leaves.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "node": {"type": "string", "description": "Note id or slug"},
                "depth": {"type": "integer", "default": 3},
            },
            "required": ["node"],
        },
    },
    {
        "name": "levi_sefirot_show",
        "description": "Show one Sefirot notebook note with its Layer 2 links, backlinks, parent path, and child notes.",
        "inputSchema": {
            "type": "object",
            "properties": {"node": {"type": "string"}},
            "required": ["node"],
        },
    },
    {
        "name": "levi_sefirot_add",
        "description": "Create a Layer 1 Sefirot notebook entry. Anchors and tags are optional; the note can later be linked to other notes or Bible verses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "body": {"type": "string"},
                "refs": {"type": "array", "items": {"type": "string"}},
                "tags": {"type": "array", "items": {"type": "string"}},
                "kind": {"type": "string", "default": "insight"},
                "parent_id": {"type": "string"},
                "confidence": {"type": "string", "default": "exploratory"},
                "slug": {"type": "string"},
            },
            "required": ["title"],
        },
    },
    {
        "name": "levi_sefirot_link",
        "description": "Add a Layer 2 personal cross-reference to a Sefirot note. Supply exactly one target: to_node (another note) or to_ref (a Bible reference).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_node": {"type": "string"},
                "to_node": {"type": "string"},
                "to_ref": {"type": "string"},
                "relation": {"type": "string", "default": "see-also"},
                "note": {"type": "string"},
                "weight": {"type": "number", "default": 1.0},
            },
            "required": ["from_node"],
        },
    },
    {
        "name": "levi_sefirot_list",
        "description": "List Sefirot notebook entries, optionally filtered by kind or tag.",
        "inputSchema": {
            "type": "object",
            "properties": {"kind": {"type": "string"}, "tag": {"type": "string"},
                           "limit": {"type": "integer", "default": 50}},
        },
    },
    {
        "name": "levi_sefirot_stats",
        "description": "Sefirot notebook statistics: notes, personal links, kinds, confidence, and sources.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "levi_doctor",
        "description": "Check database integrity, FTS indexes, language coverage, Sefirot tables, and source registry.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "levi_overview",
        "description": "A calm first-look dashboard: health, counts, recent Sefirot notes, review queue, and next steps.",
        "inputSchema": {
            "type": "object",
            "properties": {"recent": {"type": "integer", "default": 5},
                           "review": {"type": "integer", "default": 5}},
        },
    },
    {
        "name": "levi_sefirot_path",
        "description": "Find the shortest retraceable connection between two Sefirot notes, following personal links and parent/child edges in both directions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "from_node": {"type": "string"},
                "to_node": {"type": "string"},
                "depth": {"type": "integer", "default": 6},
            },
            "required": ["from_node", "to_node"],
        },
    },
    {
        "name": "levi_sefirot_review",
        "description": "Return a small review queue: seed/exploratory notes, open questions, missing anchors, and notes without personal links.",
        "inputSchema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "default": 10}},
        },
    },
    {
        "name": "levi_sefirot_unlink",
        "description": "Remove one personal cross-reference from a Sefirot note by link id. Use levi_sefirot_show to see link ids.",
        "inputSchema": {
            "type": "object",
            "properties": {"link_id": {"type": "integer"}},
            "required": ["link_id"],
        },
    },
    {
        "name": "levi_backup",
        "description": "Make a safe, quick-checked SQLite backup of Levi's database.",
        "inputSchema": {
            "type": "object",
            "properties": {"dir": {"type": "string"}, "keep": {"type": "integer", "default": 10}},
        },
    },
    {
        "name": "levi_stats",
        "description": "Database statistics and source inventory.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "levi_ask",
        "description": "Retrieve source-grounded study material for a question and return the ready-to-use prompt/context. The client LLM does the final synthesis.",
        "inputSchema": {
            "type": "object",
            "properties": {"question": {"type": "string"}, "n": {"type": "integer", "default": 6}},
            "required": ["question"],
        },
    },
]


def _text(obj) -> str:
    if isinstance(obj, str):
        return obj
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def _call(name: str, args: dict) -> str:
    try:
        uid = users.current_user_id()
    except Exception:
        uid = None
    if name == "levi_whoami":
        return _text(users.whoami())
    if name == "levi_user_notebook":
        current = users.resolve_user()
        data = users.read_notebook(current, ensure=True)
        status = users.whoami(current)
        data["indexed"] = status.get("notebook_indexed", False)
        data["thread_id"] = status.get("notebook_thread_id")
        if not args.get("include_markdown", True):
            data.pop("text", None)
        return _text(data)
    if name == "levi_user_remember":
        current = users.resolve_user()
        return _text(users.remember(
            current, args["text"], section=args.get("section", "Personal context"),
            title=args.get("title", ""), refs=args.get("refs") or [],
            tags=args.get("tags") or []))
    if name == "levi_verse":
        v = query.get_verse(args["ref"], args.get("translations"))
        return _text(v or {"error": "not found"})
    if name == "levi_interlinear":
        return _text(query.interlinear(args["ref"]) or {"error": "not found"})
    if name == "levi_search":
        return _text(query.search(args["query"], limit=args.get("limit", 20),
                                  testament=args.get("testament"), book=args.get("book"),
                                  translation=args.get("translation")))
    if name == "levi_word":
        return _text(query.word_lookup(args["query"], limit=args.get("limit", 30)))
    if name == "levi_crossref":
        return _text(query.crossrefs(args["ref"], limit=args.get("limit", 30),
                                     min_votes=args.get("min_votes", 0)))
    if name == "levi_context":
        if args.get("format") == "json":
            return _text(query.context_json(args["ref"], full=bool(args.get("full")),
                                            user_id=uid))
        return _text(query.context_markdown(args["ref"], full=bool(args.get("full")),
                                            user_id=uid))
    if name == "levi_language":
        return _text(query.language(args["ref"]) or {"error": "not found"})
    if name == "levi_commentary":
        return _text(query.commentary(args["ref"], limit=args.get("limit", 20)))
    if name == "levi_topic":
        if args.get("verse"):
            return _text(query.topics_for(args["verse"]))
        return _text(query.topic_search(args.get("query", ""), limit=args.get("limit", 30)))
    if name == "levi_chunks":
        return _text(query.chunks(args["ref"]))
    if name == "levi_purpose":
        return _text(query.purpose(args["ref"]) or {"error": "not found"})
    if name == "levi_book_overlap":
        return _text(query.book_overlap(args["book"], limit=args.get("limit", 15)))
    if name == "levi_character":
        return _text(query.character_search(args["query"], limit=args.get("limit", 20)))
    if name == "levi_ancient_versions":
        v = query.get_verse(args["ref"])
        return _text((v or {}).get("ancient_versions", []))
    if name == "levi_sefaria":
        from . import sefaria
        return _text(sefaria.fetch_verse(
            args["ref"], args.get("commentators") or ("rashi", "ibn_ezra", "ramban"),
            refresh=args.get("refresh", False)))
    if name == "levi_notes":
        return _text(query.list_notes(ref=args.get("ref"), limit=args.get("limit", 50)))
    if name == "levi_sefirot_recall":
        from . import sefirot
        return _text(sefirot.recall(args.get("query", ""), ref=args.get("ref"),
                                    depth=args.get("depth", 1), limit=args.get("limit", 20),
                                    kind=args.get("kind"), tag=args.get("tag"),
                                    user_id=uid))
    if name == "levi_sefirot_scan":
        from . import sefirot
        include_users = args.get("include_users")
        if include_users is None:
            include_users = args.get("path") is None
        return _text(sefirot.scan(args.get("path"),
                                  archive_missing=args.get("archive_missing", True),
                                  include_users=bool(include_users)))
    if name == "levi_sefirot_threads":
        from . import sefirot
        return _text(sefirot.threads(limit=args.get("limit", 50), user_id=uid))
    if name == "levi_sefirot_mesh":
        from . import sefirot
        return _text(sefirot.mesh(args["ref"], limit=args.get("limit", 100),
                                     depth=args.get("depth", 1), user_id=uid))
    if name == "levi_sefirot_trace":
        from . import sefirot
        return _text(sefirot.trace(args["node"], depth=args.get("depth", 3),
                                   user_id=uid))
    if name == "levi_sefirot_show":
        from . import sefirot
        return _text(sefirot.show(args["node"], user_id=uid) or {"error": "not found"})
    if name == "levi_sefirot_add":
        from . import sefirot
        return _text(sefirot.create_node(
            title=args["title"], body=args.get("body", ""), refs=args.get("refs") or [],
            tags=args.get("tags") or [], kind=args.get("kind", "insight"),
            parent_id=args.get("parent_id"), confidence=args.get("confidence", "exploratory"),
            slug=args.get("slug"), user_id=uid))
    if name == "levi_sefirot_link":
        from . import sefirot
        return _text(sefirot.add_link(
            args["from_node"], to_node=args.get("to_node"), to_ref=args.get("to_ref"),
            relation=args.get("relation", "see-also"), note=args.get("note", ""),
            weight=args.get("weight", 1.0), user_id=uid))
    if name == "levi_sefirot_list":
        from . import sefirot
        return _text(sefirot.list_nodes(kind=args.get("kind"), tag=args.get("tag"),
                                        limit=args.get("limit", 50), user_id=uid))
    if name == "levi_sefirot_stats":
        from . import sefirot
        return _text(sefirot.stats())
    if name == "levi_doctor":
        return _text(query.doctor())
    if name == "levi_overview":
        return _text(query.overview(recent_limit=args.get("recent", 5),
                                    review_limit=args.get("review", 5), user_id=uid))
    if name == "levi_sefirot_path":
        from . import sefirot
        return _text(sefirot.find_path(args["from_node"], args["to_node"],
                                       max_depth=args.get("depth", 6), user_id=uid))
    if name == "levi_sefirot_review":
        from . import sefirot
        return _text(sefirot.review(limit=args.get("limit", 10), user_id=uid))
    if name == "levi_sefirot_unlink":
        from . import sefirot
        return _text(sefirot.unlink(args["link_id"], user_id=uid))
    if name == "levi_backup":
        from . import db
        return _text(db.backup(query.DB_PATH, dest_dir=args.get("dir"),
                               keep=args.get("keep", 10)))
    if name == "levi_stats":
        return _text(query.stats())
    if name == "levi_ask":
        hits = query.search(args["question"], limit=args.get("n", 6))
        parts = []
        try:
            from . import sefirot
            nb = sefirot.recall(args["question"], limit=5, depth=1, user_id=uid)
            if nb.get("nodes"):
                parts.append(sefirot.to_markdown(nb, max_nodes=5))
        except Exception:
            pass
        for h in hits:
            if "error" in h:
                continue
            ref = f"{h['book']} {h['chapter']}:{h['verse']}"
            parts.append(query.context_markdown(ref, user_id=uid))
        return "\n\n---\n\n".join(parts)
    return _text({"error": f"unknown tool: {name}"})


def handle(msg: dict):
    method = msg.get("method")
    mid = msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {"listChanged": False},
                             "prompts": {"listChanged": False}},
            "serverInfo": {"name": "levi-monster", "version": __version__},
            "instructions": _instructions(),
        }}
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"prompts": PROMPTS}}
    if method == "prompts/get":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "study_passage":
            ref = str(args.get("ref", "")).strip()
            question = str(args.get("question", "")).strip()
            text = (
                f"Study {ref} with Levi.\n\n"
                "0. Call `levi_whoami` and read `levi_user_notebook` so you know who you are "
                "working with and what they already told you. Use confirmed personal context; "
                "do not recite private details unnecessarily. Never ask for a key or token.\n"
                "1. Call `levi_context` for the passage. Read the text first.\n"
                "2. Use `levi_interlinear`, `levi_language`, and `levi_word` only where they add "
                "something real. Do not force a word study.\n"
                "3. Compare ancient witnesses with `levi_ancient_versions`; label reconstruction "
                "and translation.\n"
                "4. Use `levi_crossref` and `levi_topic` for context, then `levi_commentary` for "
                "later interpretation. Keep commentary separate from the text.\n"
                "5. Call `levi_sefirot_recall` for the topic and `levi_sefirot_mesh` for the "
                "reference. Report the verse text, every notebook memory anchored there, and "
                "the strongest Bible cross-references. Treat section and thread names only as "
                "labels for where a memory lives.\n"
                "6. Answer in layers and name uncertainty. Never invent a citation.\n"
            )
            if question:
                text += f"\nQuestion to keep in view: {question}\n"
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "description": "Layered study of one passage",
                "messages": [{"role": "user", "content": {"type": "text", "text": text}}],
            }}
        if name == "recall_notebook":
            query_text = str(args.get("query", "")).strip()
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "description": "Recall and retrace Levi's notebook",
                "messages": [{"role": "user", "content": {"type": "text", "text": (
                    f"Recall Levi's prior study for: {query_text}\n\n"
                    "Call `levi_whoami` and `levi_user_notebook` first so the recall is scoped to "
                    "the current user's notebook and personal context. Then call "
                    "`levi_sefirot_recall`. If the user gave a Bible reference, call "
                    "`levi_sefirot_mesh` to get the verse text, its anchored notebook memories, and "
                    "ranked Bible cross-references. Follow a cross-reference only when it helps the "
                    "question. Report memories by their verse anchor; section and thread names are "
                    "storage labels, not evidence. Distinguish settled notes from exploratory ones. "
                    "Do not create or change notes unless the user asks."
                )}}],
            }}
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32602, "message": f"Unknown prompt: {name}"}}
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            text = _call(name, args)
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": text}], "isError": False}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True}}
    if method in ("shutdown", "exit"):
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        try:
            out = handle(msg)
            if out is not None:
                sys.stdout.write(json.dumps(out, ensure_ascii=False, default=str) + "\n")
                sys.stdout.flush()
        except Exception:
            traceback.print_exc(file=sys.stderr)
            if "id" in msg:
                sys.stdout.write(json.dumps({
                    "jsonrpc": "2.0", "id": msg.get("id"),
                    "error": {"code": -32603, "message": "internal error"}}) + "\n")
                sys.stdout.flush()


if __name__ == "__main__":
    main()
