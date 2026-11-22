"""Sefirot — Levi's study notebook and personal cross-reference graph.

This module is deliberately separate from the simple ``notes`` table.  The
point is not to store another flat note.  The point is to store a small,
retraceable study memory:

Layer 1 — ``sefirot_nodes``
    A notebook entry: a title, body, scripture anchors, tags, confidence,
    provenance, and an optional parent notebook entry.  A study thread is one
    Markdown file stored as ``kind='study'``; each ``##`` heading becomes a
    ``kind='section'`` chunk under it.

Verse memory index — ``sefirot_ref_index``
    A derived index of where notebook memories are anchored.  Explicit
    citations are indexed by thread and section so ``mesh`` can attach every
    memory to its verse, then follow Bible cross-references to neighboring
    verses.  Section titles are labels, not matching keys.

Layer 2 — ``sefirot_links``
    Personal cross-references owned by a Layer 1 entry.  A link points to a
    Bible reference (``to_ref``) or to another Layer 1 entry (``to_node``).
    That is how a notebook entry references Layer 2, while still being able
    to reference Layer 1.

Searching ``recall`` returns direct hits plus linked notes.  ``trace`` walks
the links and parent/child tree so a study path can be retraced like an
engram.  The seed entries are marked as seed/working notes, not doctrine.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from . import db, query
from .config import (
    BOOKS, CHAPTER_COUNTS, STUDIES_DIR, parse_ref, resolve_book,
)

RELATIONS = (
    "see-also", "echo", "contrast", "theme", "fulfills", "supports",
    "depends", "corrects", "question", "language-evidence", "method", "anchor",
)
KINDS = (
    "insight", "question", "theme", "synthesis", "method", "lexicon",
    "history", "language", "seed", "study", "section",
)
CONFIDENCES = ("seed", "exploratory", "working", "settled")

_UNSET = object()

# ── Small helpers ────────────────────────────────────────────────────


def _c(conn=None):
    return conn if conn is not None else query.conn()


def _load(value, default):
    try:
        return json.loads(value) if value else default
    except (TypeError, ValueError):
        return default


def _dump(value):
    return json.dumps(value, ensure_ascii=False)


def _visible(node: dict | None, user_id: str | None = None) -> bool:
    """Shared notes (NULL owner) plus the current user's notes are visible."""
    if node is None or not user_id:
        return True
    return node.get("user_id") in (None, "", user_id)


def _scope_sql(alias: str, user_id: str | None, include_shared: bool = True):
    """Small SQL fragment for personal scoping.

    Existing study threads and seed examples have ``user_id IS NULL`` and stay
    shared.  User notebooks and notes created while a user is active carry the
    user id and are visible only to that user.
    """
    if not user_id:
        return "", []
    if include_shared:
        return f" AND ({alias}.user_id IS NULL OR {alias}.user_id=?)", [user_id]
    return f" AND {alias}.user_id=?", [user_id]


def _normalize_tags(tags) -> list[str]:
    if tags is None:
        return []
    if isinstance(tags, str):
        tags = re.split(r"[,;]", tags)
    out = []
    for tag in tags:
        tag = str(tag).strip()
        if tag and tag not in out:
            out.append(tag)
    return out


def _slugify(value: str) -> str:
    value = (value or "").strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "note"


def _parse_one(ref: str) -> dict | None:
    """Parse a user reference or a canonical ID such as ``Genesis.1.1``."""
    ref = (ref or "").strip()
    if not ref:
        return None
    p = parse_ref(ref)
    if p:
        return p
    m = re.match(r"^(.+?)\.(\d+)(?:\.(\d+)(?:[-–](\d+))?)?$", ref)
    if not m:
        return None
    book = resolve_book(m.group(1))
    if not book:
        return None
    ch = int(m.group(2))
    v1 = int(m.group(3)) if m.group(3) else None
    v2 = int(m.group(4)) if m.group(4) else v1
    return {"book": book, "chapter": ch, "verse": v1, "verse_end": v2}


def _valid_chapter(book: str, chapter: int) -> bool:
    return 1 <= chapter <= CHAPTER_COUNTS.get(book, 999)


def _ref_display(ref_id: str) -> str:
    parts = str(ref_id).split(".")
    if len(parts) == 3:
        return f"{parts[0]} {parts[1]}:{parts[2]}"
    if len(parts) == 2:
        return f"{parts[0]} {parts[1]}"
    return str(ref_id)


# ── Scripture reference extraction from study Markdown ──────────────

def _book_aliases() -> set[str]:
    aliases: set[str] = set()
    roman = {"1": "I", "2": "II", "3": "III"}
    extras = {
        "Psalm", "Song of Songs", "Canticles", "Qoheleth", "Apocalypse",
        "Jn", "Mt", "Mk", "Lk", "Mtt", "Rom", "Gal", "Eph", "Phil", "Col",
        "Heb", "Jas", "Pet", "Thess", "Tim", "Cor", "Chr", "Sam", "Kgs",
    }
    for book in BOOKS:
        keys = (book["full"], book["short"], book["kjv"], book["step"])
        for key in keys:
            if not key:
                continue
            aliases.add(key)
            if key[0] in roman:
                aliases.add(f"{roman[key[0]]} {key[1:]}")
    aliases.update(extras)
    return aliases


def _book_pattern(alias: str) -> str:
    text = re.sub(r"\s+", " ", alias.strip())
    text = re.sub(r"(?<=[0-9])(?=[A-Za-z])", " ", text)
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    tokens = [re.escape(token) for token in text.split(" ") if token]
    return r"\s*".join(tokens)


_BOOK_RE = "|".join(
    _book_pattern(alias) for alias in sorted(_book_aliases(), key=len, reverse=True)
)
_REF_RE = re.compile(
    rf"(?<![A-Za-z0-9])(?P<book>{_BOOK_RE})\.?[ \t]+"
    rf"(?P<chapter>\d{{1,3}})"
    rf"(?::(?P<v1>\d{{1,3}})(?:[ \t]*(?:[-–—]|\bto\b)[ \t]*(?P<v2>\d{{1,3}}))?)?"
    rf"(?P<tail>(?:[ \t]*[,;][ \t]*\d{{1,3}}"
    rf"(?:[ \t]*(?:[-–—]|\bto\b)[ \t]*\d{{1,3}})?)*)",
    re.IGNORECASE,
)


def extract_refs(text: str) -> tuple[list[str], dict[str, str]]:
    """Find scripture citations in prose and return canonical refs + raw labels.

    The extractor handles ordinary citations such as ``John 6:35``,
    ``1 Cor 13:4-7``, ``Ps 23`` and short comma lists such as
    ``John 6:35, 48, 51``.  It is deliberately conservative: a match must
    begin with a known book name and include a chapter number.
    """
    text = text or ""
    refs: list[str] = []
    raw: dict[str, str] = {}

    def add(piece: str, matched: str):
        try:
            found = canon_refs([piece])
        except ValueError:
            return
        for item in found:
            if item not in refs:
                refs.append(item)
            raw.setdefault(item, matched)

    for match in _REF_RE.finditer(text):
        book = match.group("book").strip()
        if not resolve_book(book):
            continue
        chapter = int(match.group("chapter"))
        v1 = match.group("v1")
        v2 = match.group("v2")
        matched = " ".join(match.group(0).split())
        tail = match.group("tail") or ""
        more = [
            (int(a), int(b) if b else None)
            for a, b in re.findall(
                rf"(\d{{1,3}})(?:[ \t]*(?:[-–—]|\bto\b)[ \t]*(\d{{1,3}}))?",
                tail,
                re.IGNORECASE,
            )
        ]
        if v1 is not None:
            base = f"{book} {chapter}:{v1}"
            if v2:
                base += f"-{v2}"
            add(base, matched)
            for start, end in more:
                piece = f"{book} {chapter}:{start}"
                if end:
                    piece += f"-{end}"
                add(piece, matched)
        else:
            add(f"{book} {chapter}", matched)
            for start, end in more:
                if end:
                    for n in range(start, min(end, start + 100) + 1):
                        add(f"{book} {n}", matched)
                else:
                    add(f"{book} {start}", matched)
    return refs, raw


def _clean_markdown_body(text: str) -> str:
    """Drop metadata comments while keeping the readable study prose."""
    return re.sub(r"<!--.*?-->", "", text or "", flags=re.S).strip()


def _tag_header(text: str) -> list[str] | None:
    text = (text or "").strip()
    if not (text.startswith("[") and text.endswith("]")):
        return None
    return [part.strip() for part in text[1:-1].split(",") if part.strip()]


def parse_study_markdown(text: str, fallback_title: str = "Study") -> dict:
    """Parse one study session into a thread and its ``##`` sections.

    Older Levi studies often begin with a metadata heading such as
    ``# [bible, levi, tech]`` followed by the real title.  That tag heading is
    recognized and stored as tags instead of becoming the thread name.
    """
    title = ""
    tags: list[str] = []
    preamble: list[str] = []
    sections: list[dict] = []
    current: dict | None = None
    in_fence = False
    for line_no, raw_line in enumerate((text or "").splitlines(), 1):
        line = raw_line.rstrip("\n")
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            if current is not None:
                current["body_lines"].append(line)
            else:
                preamble.append(line)
            continue
        heading = None
        if not in_fence:
            m = re.match(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", line)
            if m:
                heading = (len(m.group(1)), m.group(2).strip())
        if heading:
            level, heading_text = heading
            if level == 1:
                parsed_tags = _tag_header(heading_text)
                if parsed_tags is not None:
                    for tag in parsed_tags:
                        if tag and tag not in tags:
                            tags.append(tag)
                    continue
                if not title:
                    title = heading_text
                    continue
            if level == 2:
                if current is not None:
                    sections.append(current)
                current = {"heading": heading_text, "line": line_no, "body_lines": []}
                continue
        if current is not None:
            current["body_lines"].append(line)
        else:
            preamble.append(line)
    if current is not None:
        sections.append(current)

    title = title or fallback_title
    body = _clean_markdown_body("\n".join(preamble))
    used_anchors: dict[str, int] = {}
    out_sections = []
    for position, section in enumerate(sections, 1):
        heading_text = section["heading"]
        anchor = _slugify(heading_text)
        used_anchors[anchor] = used_anchors.get(anchor, 0) + 1
        if used_anchors[anchor] > 1:
            anchor = f"{anchor}-{used_anchors[anchor]}"
        section_body = _clean_markdown_body("\n".join(section["body_lines"]))
        refs, raw = extract_refs(f"{heading_text}\n{section_body}")
        out_sections.append({
            "heading": heading_text,
            "slug": anchor,
            "body": section_body,
            "position": position,
            "line": section.get("line", 0),
            "refs": refs,
            "raw_refs": sorted(set(raw.values())),
            "raw_map": raw,
        })
    refs, raw = extract_refs(body)
    return {
        "title": title.strip() or fallback_title,
        "tags": tags,
        "body": body,
        "refs": refs,
        "raw_refs": sorted(set(raw.values())),
        "raw_map": raw,
        "sections": out_sections,
    }


def canon_refs(refs) -> list[str]:
    """Normalize references to canonical verse/chapter IDs.

    Ranges are expanded up to 100 verses so recall can match individual
    verses.  A very large range is stored as a single range label instead of
    exploding the note.
    """
    if refs is None:
        return []
    if isinstance(refs, str):
        refs = [refs]
    out: list[str] = []
    for raw in refs:
        if raw is None:
            continue
        for chunk in re.split(r"[;\n]+", str(raw)):
            for piece in re.split(r",", chunk):
                piece = piece.strip()
                if not piece:
                    continue
                p = _parse_one(piece)
                if not p:
                    raise ValueError(f"cannot parse reference: {piece}")
                book, ch = p["book"], p["chapter"]
                if not _valid_chapter(book, ch):
                    raise ValueError(f"chapter out of range: {piece}")
                if p["verse"] is None:
                    item = f"{book}.{ch}"
                else:
                    v1 = int(p["verse"])
                    v2 = int(p["verse_end"] or v1)
                    if v2 < v1:
                        v1, v2 = v2, v1
                    if v1 < 1:
                        raise ValueError(f"verse out of range: {piece}")
                    if v2 - v1 > 100:
                        item = f"{book}.{ch}.{v1}-{v2}"
                    else:
                        for v in range(v1, v2 + 1):
                            item = f"{book}.{ch}.{v}"
                            if item not in out:
                                out.append(item)
                        continue
                if item not in out:
                    out.append(item)
    return out


def _ref_matches(node_ref: str, wanted: str) -> bool:
    """Return True when a note anchor overlaps a wanted canonical ref."""
    if node_ref == wanted:
        return True
    # A chapter anchor covers every verse in that chapter.
    if node_ref.count(".") == 1 and wanted.startswith(node_ref + "."):
        return True
    if wanted.count(".") == 1 and node_ref.startswith(wanted + "."):
        return True
    # A stored range covers individual verses; a wanted range overlaps if
    # either endpoint falls inside the other.
    for a, b in ((node_ref, wanted), (wanted, node_ref)):
        if "-" in a:
            base, rng = a.rsplit(".", 1)
            try:
                lo, hi = [int(x) for x in rng.split("-", 1)]
            except ValueError:
                continue
            if b.startswith(base + "."):
                tail = b.rsplit(".", 1)[-1]
                try:
                    if lo <= int(tail) <= hi:
                        return True
                except ValueError:
                    pass
    return False


def _get_node(c, key) -> dict | None:
    if key is None:
        return None
    s = str(key).strip()
    if not s:
        return None
    row = None
    if re.fullmatch(r"\d+", s):
        row = c.execute("SELECT * FROM sefirot_nodes WHERE id=?", (int(s),)).fetchone()
    if row is None:
        row = c.execute("SELECT * FROM sefirot_nodes WHERE slug=? COLLATE NOCASE", (s,)).fetchone()
    if row is None:
        row = c.execute("SELECT * FROM sefirot_nodes WHERE title=? COLLATE NOCASE", (s,)).fetchone()
    return _node_dict(row) if row else None


def _node_dict(row) -> dict:
    d = dict(row)
    d["refs"] = _load(d.get("refs"), [])
    d["tags"] = _load(d.get("tags"), [])
    d["meta"] = _load(d.get("meta"), {})
    d["ref_labels"] = [_ref_display(x) for x in d["refs"]]
    return d


def _basic_node(c, node_id: int) -> dict | None:
    row = c.execute("SELECT id,slug,title,kind,confidence FROM sefirot_nodes WHERE id=?", (node_id,)).fetchone()
    return dict(row) if row else None


def _out_links(c, node_id: int, user_id: str | None = None) -> list[dict]:
    sql = (
        "SELECT l.*, n.title AS to_title, n.slug AS to_slug, n.kind AS to_kind, "
        "n.user_id AS to_user_id "
        "FROM sefirot_links l LEFT JOIN sefirot_nodes n ON n.id=l.to_node "
        "WHERE l.from_node=?"
    )
    args = [node_id]
    if user_id:
        sql += " AND (l.to_node IS NULL OR n.user_id IS NULL OR n.user_id=?)"
        args.append(user_id)
    sql += " ORDER BY l.weight DESC, l.id"
    rows = c.execute(sql, args).fetchall()
    out = []
    for row in rows:
        d = dict(row)
        d["direction"] = "out"
        d["target_type"] = "node" if d.get("to_node") else "ref"
        d["target_label"] = d.get("to_title") or _ref_display(d.get("to_ref") or "")
        d["to_ref_label"] = _ref_display(d["to_ref"]) if d.get("to_ref") else ""
        out.append(d)
    return out


def _in_links(c, node_id: int, user_id: str | None = None) -> list[dict]:
    sql = (
        "SELECT l.*, n.title AS from_title, n.slug AS from_slug, n.kind AS from_kind, "
        "n.user_id AS from_user_id "
        "FROM sefirot_links l LEFT JOIN sefirot_nodes n ON n.id=l.from_node "
        "WHERE l.to_node=?"
    )
    args = [node_id]
    if user_id:
        sql += " AND (n.user_id IS NULL OR n.user_id=?)"
        args.append(user_id)
    sql += " ORDER BY l.weight DESC, l.id"
    rows = c.execute(sql, args).fetchall()
    out = []
    for row in rows:
        d = dict(row)
        d["direction"] = "in"
        d["target_type"] = "node"
        d["target_label"] = d.get("from_title") or ""
        out.append(d)
    return out


def _children(c, node_id: int, user_id: str | None = None) -> list[dict]:
    sql = "SELECT * FROM sefirot_nodes WHERE parent_id=? AND archived=0"
    args = [node_id]
    fragment, extra = _scope_sql("sefirot_nodes", user_id)
    sql += fragment
    args.extend(extra)
    sql += " ORDER BY id"
    rows = c.execute(sql, args).fetchall()
    out = [_node_dict(r) for r in rows]
    out.sort(key=lambda n: (
        (n.get("meta") or {}).get("position", n["id"]), n["id"]
    ))
    return out


def _parent_chain(c, node: dict, user_id: str | None = None) -> list[dict]:
    out = []
    seen = {node["id"]}
    cur = node
    while cur.get("parent_id"):
        pid = cur["parent_id"]
        if pid in seen:
            break
        seen.add(pid)
        parent = _get_node(c, pid)
        if not parent or not _visible(parent, user_id):
            break
        out.append({"id": parent["id"], "slug": parent["slug"], "title": parent["title"]})
        cur = parent
    return list(reversed(out))


def _reindex_node(c, node_id: int):
    c.execute("DELETE FROM sefirot_fts WHERE node_id=?", (node_id,))
    row = c.execute("SELECT id,title,body,refs,tags,archived FROM sefirot_nodes WHERE id=?", (node_id,)).fetchone()
    if row and not row["archived"]:
        c.execute(
            "INSERT INTO sefirot_fts(node_id,title,body,refs,tags) VALUES(?,?,?,?,?)",
            (row["id"], row["title"] or "", row["body"] or "", row["refs"] or "[]", row["tags"] or "[]"),
        )
    c.commit()


def reindex(conn=None):
    c = _c(conn)
    c.execute("DELETE FROM sefirot_fts")
    c.execute(
        "INSERT INTO sefirot_fts(node_id,title,body,refs,tags) "
        "SELECT id,title,body,refs,tags FROM sefirot_nodes WHERE archived=0"
    )
    c.commit()


# ── Layer 1: notebook entries ────────────────────────────────────────


def create_node(title: str, body: str = "", refs=(), tags=(), kind: str = "insight",
                parent_id=None, confidence: str = "exploratory", source: str = "levi",
                slug: str | None = None, meta: dict | None = None, user_id: str | None = None,
                conn=None) -> dict:
    """Create a Layer 1 notebook entry and return it with its Layer 2 links."""
    c = _c(conn)
    _ensure_thread_schema(c)
    title = (title or "").strip()
    if not title:
        raise ValueError("title is required")
    refs = canon_refs(refs)
    tags = _normalize_tags(tags)
    kind = (kind or "insight").strip() or "insight"
    confidence = (confidence or "exploratory").strip() or "exploratory"
    source = (source or "levi").strip() or "levi"
    if parent_id not in (None, "", 0, "0"):
        parent = _get_node(c, parent_id)
        if not parent or not _visible(parent, user_id):
            raise ValueError(f"parent note not found: {parent_id}")
        parent_id = parent["id"]
    else:
        parent_id = None
    base = _slugify(slug or title)
    candidate = base
    n = 2
    while c.execute("SELECT 1 FROM sefirot_nodes WHERE slug=? COLLATE NOCASE", (candidate,)).fetchone():
        candidate = f"{base}-{n}"
        n += 1
    cur = c.execute(
        "INSERT INTO sefirot_nodes(slug,title,body,kind,refs,tags,parent_id,confidence,source,meta,user_id) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (candidate, title, body or "", kind, _dump(refs), _dump(tags), parent_id,
         confidence, source, _dump(meta or {}), user_id),
    )
    c.commit()
    _reindex_node(c, cur.lastrowid)
    return show(cur.lastrowid, conn=c, user_id=user_id)


def update_node(node, title: str | None = None, body: str | None = None, refs=_UNSET,
                tags=_UNSET, kind: str | None = None, confidence: str | None = None,
                parent_id=_UNSET, meta: dict | None = None, user_id: str | None = None,
                conn=None) -> dict:
    c = _c(conn)
    _ensure_thread_schema(c)
    cur = _get_node(c, node)
    if not cur or not _visible(cur, user_id):
        raise ValueError(f"note not found: {node}")
    fields = {}
    if title is not None:
        if not str(title).strip():
            raise ValueError("title cannot be empty")
        fields["title"] = str(title).strip()
    if body is not None:
        fields["body"] = body
    if refs is not _UNSET:
        fields["refs"] = _dump(canon_refs(refs))
    if tags is not _UNSET:
        fields["tags"] = _dump(_normalize_tags(tags))
    if kind is not None:
        fields["kind"] = kind
    if confidence is not None:
        fields["confidence"] = confidence
    if parent_id is not _UNSET:
        if parent_id in (None, "", 0, "0"):
            fields["parent_id"] = None
        else:
            parent = _get_node(c, parent_id)
            if not parent or not _visible(parent, user_id):
                raise ValueError(f"parent note not found: {parent_id}")
            fields["parent_id"] = parent["id"]
    if meta is not None:
        fields["meta"] = _dump(meta)
    if fields:
        fields["updated"] = "CURRENT_TIMESTAMP"
        assignments = ", ".join(
            f"{k}=CURRENT_TIMESTAMP" if k == "updated" else f"{k}=?" for k in fields
        )
        values = [v for k, v in fields.items() if k != "updated"]
        c.execute(f"UPDATE sefirot_nodes SET {assignments} WHERE id=?", (*values, cur["id"]))
        c.commit()
        _reindex_node(c, cur["id"])
    return show(cur["id"], conn=c, user_id=user_id)


def archive_node(node, conn=None, user_id: str | None = None) -> dict:
    c = _c(conn)
    _ensure_thread_schema(c)
    cur = _get_node(c, node)
    if not cur or not _visible(cur, user_id):
        raise ValueError(f"note not found: {node}")
    if cur.get("kind") == "study":
        _archive_thread(c, cur["id"])
    else:
        _archive_ids(c, [cur["id"]])
    c.commit()
    return {"archived": cur["id"]}


def show(node, conn=None, user_id: str | None = None) -> dict | None:
    c = _c(conn)
    _ensure_thread_schema(c)
    n = _get_node(c, node)
    if not n or not _visible(n, user_id):
        return None
    n["links"] = _out_links(c, n["id"], user_id=user_id)
    n["backlinks"] = _in_links(c, n["id"], user_id=user_id)
    n["children"] = _children(c, n["id"], user_id=user_id)
    parent = _get_node(c, n["parent_id"]) if n.get("parent_id") else None
    n["parent"] = parent if _visible(parent, user_id) else None
    n["path"] = _parent_chain(c, n, user_id=user_id)
    thread = _thread_for_node(c, n)
    n["thread"] = _thread_compact(thread)
    if n.get("kind") == "study":
        section_sql = (
            "SELECT COUNT(*) FROM sefirot_nodes WHERE parent_id=? AND kind='section' AND archived=0"
        )
        section_args = [n["id"]]
        extra, args2 = _scope_sql("sefirot_nodes", user_id)
        section_sql += extra
        section_args.extend(args2)
        n["section_count"] = c.execute(section_sql, section_args).fetchone()[0]
        try:
            n["ref_count"] = c.execute(
                "SELECT COUNT(*) FROM sefirot_ref_index WHERE thread_id=?", (n["id"],)
            ).fetchone()[0]
        except sqlite3.OperationalError:
            n["ref_count"] = 0
    for child in n["children"]:
        child["thread"] = _thread_compact(thread) if thread else None
    return n


def list_nodes(kind: str | None = None, tag: str | None = None, limit: int = 50,
               include_archived: bool = False, conn=None,
               user_id: str | None = None) -> list[dict]:
    c = _c(conn)
    _ensure_thread_schema(c)
    sql = "SELECT * FROM sefirot_nodes"
    args = []
    clauses = []
    if not include_archived:
        clauses.append("archived=0")
    if kind:
        clauses.append("kind=?")
        args.append(kind)
    if user_id:
        clauses.append("(user_id IS NULL OR user_id=?)")
        args.append(user_id)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY updated DESC, id DESC LIMIT ?"
    args.append(max(1, min(int(limit), 500)))
    rows = c.execute(sql, args).fetchall()
    out = []
    for row in rows:
        n = _node_dict(row)
        if tag and tag not in n["tags"]:
            continue
        thread = _thread_for_node(c, n)
        if thread and thread["id"] != n["id"]:
            n["thread"] = _thread_compact(thread)
        n["link_count"] = c.execute("SELECT COUNT(*) FROM sefirot_links WHERE from_node=?", (n["id"],)).fetchone()[0]
        out.append(n)
    return out


# ── Study threads: Markdown sessions and their verse memory index ─────


def _ensure_thread_schema(c):
    """Add the small additive schema used by study-thread indexing."""
    try:
        c.execute("SELECT source_path,user_id FROM sefirot_nodes LIMIT 1")
        c.execute("SELECT 1 FROM sefirot_ref_index LIMIT 1")
    except sqlite3.OperationalError:
        db.ensure_schema(c)


def _unique_node_slug(c, base: str, current_id: int | None = None) -> str:
    candidate = _slugify(base)
    n = 2
    while True:
        row = c.execute("SELECT id FROM sefirot_nodes WHERE slug=? COLLATE NOCASE",
                        (candidate,)).fetchone()
        if not row or row["id"] == current_id:
            return candidate
        candidate = f"{_slugify(base)}-{n}"
        n += 1


def _thread_for_node(c, node: dict | None) -> dict | None:
    if not node:
        return None
    if node.get("kind") == "study":
        return node
    cur = node
    seen = {cur.get("id")}
    while cur.get("parent_id"):
        pid = cur["parent_id"]
        if pid in seen:
            return None
        seen.add(pid)
        parent = _get_node(c, pid)
        if not parent:
            return None
        if parent.get("kind") == "study":
            return parent
        cur = parent
    return None


def _thread_compact(thread: dict | None) -> dict | None:
    if not thread:
        return None
    return {
        "id": thread.get("id"),
        "slug": thread.get("slug"),
        "title": thread.get("title"),
        "source_path": thread.get("source_path"),
        "source": thread.get("source") or "",
        "user_id": thread.get("user_id"),
        "is_user_notebook": (
            thread.get("source") == "user"
            or (thread.get("meta") or {}).get("type") == "user_notebook"
        ),
    }


def _sync_ref_index(c, section_id: int, thread_id: int, refs: Iterable[str],
                    raw: dict[str, str] | None = None, position: int = 0):
    c.execute("DELETE FROM sefirot_ref_index WHERE section_id=?", (section_id,))
    raw = raw or {}
    for ref in refs:
        c.execute(
            "INSERT OR IGNORE INTO sefirot_ref_index"
            "(ref,thread_id,section_id,raw,position) VALUES(?,?,?,?,?)",
            (ref, thread_id, section_id, raw.get(ref, ""), int(position or 0)),
        )


def _archive_ids(c, ids: Iterable[int]):
    ids = [int(x) for x in ids]
    if not ids:
        return
    marks = ",".join("?" for _ in ids)
    c.execute(f"UPDATE sefirot_nodes SET archived=1, updated=CURRENT_TIMESTAMP WHERE id IN ({marks})", ids)
    c.execute(f"DELETE FROM sefirot_ref_index WHERE section_id IN ({marks})", ids)
    c.execute(f"DELETE FROM sefirot_fts WHERE node_id IN ({marks})", ids)


def _archive_thread(c, thread_id: int):
    ids = [int(thread_id)]
    ids.extend(
        int(row["id"]) for row in c.execute(
            "SELECT id FROM sefirot_nodes WHERE parent_id=? AND kind='section'", (thread_id,)
        )
    )
    _archive_ids(c, ids)


def _study_file(path: Path) -> bool:
    name = path.name.lower()
    if name in ("readme.md", "readme.markdown", "index.md"):
        return False
    if name.startswith(".") or name.startswith("_"):
        return False
    return any(part.startswith(".") or part.startswith("_") for part in path.parts[:-1]) is False


def _scan_file(c, path: Path, user_id: str | None = None, source: str = "markdown",
               meta_type: str = "thread") -> dict:
    raw_text = path.read_text(encoding="utf-8")
    parsed = parse_study_markdown(raw_text, fallback_title=path.stem)
    source_path = str(path.resolve())
    digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    row = c.execute(
        "SELECT * FROM sefirot_nodes WHERE kind='study' AND source_path=?",
        (source_path,),
    ).fetchone()
    created = row is None
    thread_meta = {
        "type": meta_type,
        "path": source_path,
        "file": path.name,
        "scanned": now,
        "section_count": len(parsed["sections"]),
        "raw_refs": parsed["raw_refs"],
    }
    if user_id:
        thread_meta["user_id"] = user_id
        thread_meta["notebook"] = meta_type == "user_notebook"
    if row:
        thread_id = int(row["id"])
        c.execute(
            "UPDATE sefirot_nodes SET title=?, body=?, refs=?, tags=?, kind='study',"
            " source=?, source_path=?, source_hash=?, confidence='working', user_id=?,"
            " archived=0, meta=?, updated=CURRENT_TIMESTAMP WHERE id=?",
            (parsed["title"], parsed["body"], _dump(parsed["refs"]),
             _dump(parsed["tags"]), source, source_path, digest, user_id,
             _dump(thread_meta), thread_id),
        )
    else:
        slug = _unique_node_slug(c, parsed["title"])
        cur = c.execute(
            "INSERT INTO sefirot_nodes(slug,title,body,kind,refs,tags,parent_id,confidence,"
            "source,source_path,source_hash,meta,user_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (slug, parsed["title"], parsed["body"], "study", _dump(parsed["refs"]),
             _dump(parsed["tags"]), None, "working", source, source_path, digest,
             _dump(thread_meta), user_id),
        )
        thread_id = int(cur.lastrowid)
    thread = _get_node(c, thread_id)
    assert thread is not None
    _sync_ref_index(c, thread_id, thread_id, parsed["refs"], parsed.get("raw_map"), 0)
    _reindex_node(c, thread_id)

    kept: set[int] = set()
    for section in parsed["sections"]:
        base_slug = _slugify(f"{thread['slug']}--{section['slug']}")
        existing = c.execute(
            "SELECT * FROM sefirot_nodes WHERE slug=? COLLATE NOCASE", (base_slug,)
        ).fetchone()
        if existing and (existing["source_path"] != source_path or existing["parent_id"] != thread_id):
            base_slug = _unique_node_slug(c, base_slug)
            existing = None
        meta = {
            "type": "section",
            "path": source_path,
            "anchor": section["slug"],
            "position": section["position"],
            "line": section["line"],
            "thread_slug": thread["slug"],
            "raw_refs": section["raw_refs"],
        }
        if existing:
            section_id = int(existing["id"])
            c.execute(
                "UPDATE sefirot_nodes SET title=?, body=?, refs=?, kind='section',"
                " parent_id=?, source=?, source_path=?, source_hash=?, user_id=?,"
                " confidence='working', archived=0, meta=?, updated=CURRENT_TIMESTAMP"
                " WHERE id=?",
                (section["heading"], section["body"], _dump(section["refs"]),
                 thread_id, source, source_path, digest, user_id, _dump(meta), section_id),
            )
        else:
            slug = _unique_node_slug(c, base_slug)
            cur = c.execute(
                "INSERT INTO sefirot_nodes(slug,title,body,kind,refs,tags,parent_id,"
                "confidence,source,source_path,source_hash,meta,user_id) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (slug, section["heading"], section["body"], "section",
                 _dump(section["refs"]), "[]", thread_id, "working", source,
                 source_path, digest, _dump(meta), user_id),
            )
            section_id = int(cur.lastrowid)
        kept.add(section_id)
        _sync_ref_index(c, section_id, thread_id, section["refs"],
                        section.get("raw_map"), section["position"])
        _reindex_node(c, section_id)

    old_sections = c.execute(
        "SELECT id FROM sefirot_nodes WHERE parent_id=? AND kind='section' AND archived=0",
        (thread_id,),
    ).fetchall()
    _archive_ids(c, [int(r["id"]) for r in old_sections if int(r["id"]) not in kept])
    thread_meta["section_count"] = len(kept)
    c.execute("UPDATE sefirot_nodes SET meta=?, updated=CURRENT_TIMESTAMP WHERE id=?",
              (_dump(thread_meta), thread_id))
    c.commit()
    ref_count = c.execute(
        "SELECT COUNT(*) FROM sefirot_ref_index WHERE thread_id=?", (thread_id,)
    ).fetchone()[0]
    return {
        "ok": True,
        "path": source_path,
        "title": parsed["title"],
        "thread_id": thread_id,
        "created": created,
        "sections": len(kept),
        "refs": ref_count,
        "source": source,
        "user_id": user_id,
        "is_user_notebook": meta_type == "user_notebook",
    }


def scan_user_notebook(user=None, conn=None) -> dict:
    """Index one user's Markdown notebook into the same Sefirot graph."""
    from . import users
    c = _c(conn)
    _ensure_thread_schema(c)
    record = user if isinstance(user, dict) else users.resolve_user(explicit=user, strict=True)
    ensured = users.ensure_notebook(record)
    result = _scan_file(c, Path(ensured["path"]), user_id=record["id"],
                        source="user", meta_type="user_notebook")
    result["display_name"] = record.get("display_name") or record["id"]
    return result


def scan_user_notebooks(conn=None, registry: dict | None = None) -> dict:
    """Index every registered, active user notebook."""
    from . import users
    c = _c(conn)
    _ensure_thread_schema(c)
    reg = registry or users.ensure_registry()
    results = []
    errors = []
    for record in reg["users"].values():
        if not record.get("active", True):
            continue
        try:
            ensured = users.ensure_notebook(record)
            item = _scan_file(c, Path(ensured["path"]), user_id=record["id"],
                              source="user", meta_type="user_notebook")
            item["display_name"] = record.get("display_name") or record["id"]
            results.append(item)
        except Exception as exc:
            errors.append({"path": str(record.get("notebook") or ""),
                           "user_id": record["id"], "error": str(exc)})
            c.rollback()
    return {
        "ok": not errors,
        "files": len(results),
        "threads": len(results),
        "sections": sum(x.get("sections", 0) for x in results),
        "refs": sum(x.get("refs", 0) for x in results),
        "results": results,
        "errors": errors,
    }


def scan(path=None, archive_missing: bool | None = None, conn=None,
         include_users: bool = False) -> dict:
    """Scan Markdown study sessions and rebuild their verse memory index.

    A study file is one thread.  The first non-tag ``#`` heading names the
    thread; a leading ``# [tag, list]`` heading is stored as tags.  Each
    ``##`` heading is a section/chunk.  Scripture references are extracted
    from the prose and indexed by verse, section, and thread.

    ``include_users=True`` also scans every registered user notebook.  The CLI
    and MCP scan commands enable it by default; the low-level library default
    stays false so tests and explicit study-folder scans are predictable.
    """
    c = _c(conn)
    _ensure_thread_schema(c)
    target = Path(path) if path is not None else Path(STUDIES_DIR)
    explicit = path is not None
    if target.exists() and target.is_file():
        files = [target]
        if archive_missing is None:
            archive_missing = False
    else:
        if not target.exists():
            if explicit:
                return {"ok": False, "error": f"study path not found: {target}"}
            target.mkdir(parents=True, exist_ok=True)
        files = sorted(
            p for p in target.rglob("*")
            if p.is_file() and p.suffix.lower() in (".md", ".markdown") and _study_file(p)
        )
        if archive_missing is None:
            archive_missing = True

    seen: set[str] = set()
    errors = []
    results = []
    for file_path in files:
        try:
            seen.add(str(file_path.resolve()))
            results.append(_scan_file(c, file_path))
        except Exception as exc:  # keep one bad file from stopping the notebook
            errors.append({"path": str(file_path), "error": str(exc)})
            c.rollback()

    archived = 0
    if archive_missing:
        root = str(target.resolve())
        for row in c.execute(
            "SELECT id,source_path FROM sefirot_nodes WHERE kind='study' AND archived=0"
        ).fetchall():
            sp = row["source_path"] or ""
            if not sp or sp in seen:
                continue
            if sp == root or sp.startswith(root.rstrip("/") + "/"):
                _archive_thread(c, int(row["id"]))
                archived += 1
        c.commit()

    user_scan = {"files": 0, "threads": 0, "sections": 0, "refs": 0,
                 "results": [], "errors": []}
    if include_users:
        user_scan = scan_user_notebooks(conn=c)
        results.extend(user_scan["results"])
        errors.extend(user_scan["errors"])

    counts = {
        "files": len(files) + user_scan["files"],
        "threads": len(results),
        "sections": sum(x.get("sections", 0) for x in results),
        "refs": sum(x.get("refs", 0) for x in results),
        "study_files": len(files),
        "user_files": user_scan["files"],
        "user_threads": user_scan["threads"],
        "user_sections": user_scan["sections"],
        "user_refs": user_scan["refs"],
        "archived_threads": archived,
        "errors": errors,
    }
    return {"ok": not errors, **counts, "results": results}


def threads(limit: int = 50, conn=None, user_id: str | None = None) -> dict:
    """List study sessions, with section and reference counts."""
    c = _c(conn)
    _ensure_thread_schema(c)
    limit = max(1, min(int(limit), 200))
    sql = "SELECT * FROM sefirot_nodes WHERE kind='study' AND archived=0"
    args = []
    if user_id:
        sql += " AND (user_id IS NULL OR user_id=?)"
        args.append(user_id)
    sql += " ORDER BY updated DESC, id DESC LIMIT ?"
    args.append(limit)
    rows = c.execute(sql, args).fetchall()
    out = []
    for row in rows:
        n = _node_dict(row)
        n["is_user_notebook"] = (
            n.get("source") == "user"
            or (n.get("meta") or {}).get("type") == "user_notebook"
        )
        section_sql = (
            "SELECT COUNT(*) FROM sefirot_nodes WHERE parent_id=? AND kind='section' AND archived=0"
        )
        section_args = [n["id"]]
        extra, extra_args = _scope_sql("sefirot_nodes", user_id)
        section_sql += extra
        section_args.extend(extra_args)
        n["section_count"] = c.execute(section_sql, section_args).fetchone()[0]
        n["ref_count"] = c.execute(
            "SELECT COUNT(*) FROM sefirot_ref_index WHERE thread_id=?", (n["id"],)
        ).fetchone()[0]
        sections_sql = (
            "SELECT n.id,n.title,COALESCE(json_extract(n.meta,'$.position'),0) AS position "
            "FROM sefirot_nodes n WHERE n.parent_id=? AND n.kind='section' AND n.archived=0"
        )
        sections_args = [n["id"]]
        extra, extra_args = _scope_sql("n", user_id)
        sections_sql += extra
        sections_args.extend(extra_args)
        sections_sql += " ORDER BY position, n.id"
        n["sections"] = [
            {"id": r["id"], "title": r["title"], "position": r["position"]}
            for r in c.execute(sections_sql, sections_args)
        ]
        out.append(n)
    return {"threads": out, "count": len(out)}


def _mesh_candidates(c, wanted: list[str], user_id: str | None = None):
    prefixes = []
    for item in wanted:
        parts = item.split(".")
        if len(parts) >= 2:
            prefix = ".".join(parts[:2])
            if prefix not in prefixes:
                prefixes.append(prefix)
    if not prefixes:
        return []
    clauses = " OR ".join("i.ref LIKE ?" for _ in prefixes)
    sql = (
        "SELECT i.*, "
        "t.title AS thread_title, t.slug AS thread_slug, t.source_path AS thread_path, "
        "t.user_id AS thread_user_id, t.source AS thread_source, t.meta AS thread_meta, "
        "s.title AS section_title, s.slug AS section_slug, s.body AS section_body, "
        "s.refs AS section_refs, s.meta AS section_meta, s.source_path AS section_path, "
        "s.user_id AS section_user_id "
        "FROM sefirot_ref_index i "
        "JOIN sefirot_nodes t ON t.id=i.thread_id AND t.archived=0 "
        "JOIN sefirot_nodes s ON s.id=i.section_id AND s.archived=0 "
        f"WHERE ({clauses})"
    )
    args = [p + "%" for p in prefixes]
    if user_id:
        sql += " AND (s.user_id IS NULL OR s.user_id=?) AND (t.user_id IS NULL OR t.user_id=?)"
        args.extend([user_id, user_id])
    return c.execute(sql, args).fetchall()


def _verse_record(c, ref: str) -> dict:
    """The verse text and label that sit at one mesh node."""
    row = c.execute(
        "SELECT id,book,chapter,verse,kjv_text FROM verses WHERE id=?", (ref,)
    ).fetchone()
    item = {
        "ref": ref,
        "label": _ref_display(ref),
        "text": (row["kjv_text"] if row else "") or "",
        "exists": bool(row),
    }
    return item


def _bible_crossrefs(c, ref: str, limit: int = 12) -> list[dict]:
    """Bible cross-references for one verse, both directions, ranked by votes.

    This is the public cross-reference signal.  The notebook is attached to
    these verse nodes; section titles are never used as the matching key.
    """
    if str(ref).count(".") != 2:
        return []
    rows = []
    rows.extend(c.execute(
        "SELECT to_id AS ref,votes,source FROM cross_refs WHERE from_id=? "
        "ORDER BY votes DESC LIMIT ?", (ref, limit)).fetchall())
    rows.extend(c.execute(
        "SELECT from_id AS ref,votes,source FROM cross_refs WHERE to_id=? "
        "ORDER BY votes DESC LIMIT ?", (ref, limit)).fetchall())
    best: dict[str, dict] = {}
    for row in rows:
        target = row["ref"]
        if not target or target == ref:
            continue
        current = best.get(target)
        if current is None or (row["votes"] or 0) > (current.get("votes") or 0):
            best[target] = {
                "ref": target,
                "label": _ref_display(target),
                "votes": int(row["votes"] or 0),
                "source": row["source"] or "",
            }
    return sorted(best.values(), key=lambda x: (-x["votes"], x["ref"]))[:limit]


def _notebook_hits(c, wanted: list[str], limit: int = 50,
                   user_id: str | None = None) -> list[dict]:
    """Every notebook memory anchored or personally linked to wanted refs.

    Study sections and manual notes are treated as one kind of signal here:
    a place where Levi wrote something about a verse.  The section/thread
    title is only context for navigation, not a matching key.  Personal
    notebooks and notes are scoped to the current user; shared studies and
    NULL-owner seed notes remain visible.
    """
    hits: dict[int, dict] = {}

    def add_hit(item: dict, matched: list[str]):
        node_id = int(item["node_id"])
        current = hits.get(node_id)
        if current is None:
            hits[node_id] = item
            return
        for ref in matched:
            if ref not in current["matched_refs"]:
                current["matched_refs"].append(ref)

    for row in _mesh_candidates(c, wanted, user_id=user_id):
        matched = [w for w in wanted if _ref_matches(row["ref"], w)]
        if not matched:
            continue
        section_id = int(row["section_id"])
        thread_id = int(row["thread_id"])
        section_refs = _load(row["section_refs"], [])
        meta = _load(row["section_meta"], {})
        others = [x for x in section_refs
                  if not any(_ref_matches(x, w) for w in wanted)]
        is_thread = section_id == thread_id
        add_hit({
            "node_id": section_id,
            "title": row["section_title"],
            "kind": "study" if is_thread else "section",
            "scope": "thread" if is_thread else "section",
            "body": row["section_body"] or "",
            "source": "markdown",
            "source_path": row["section_path"] or row["thread_path"] or "",
            "refs": section_refs,
            "ref_labels": [_ref_display(x) for x in section_refs],
            "other_refs": others,
            "other_ref_labels": [_ref_display(x) for x in others],
            "matched_refs": matched,
            "thread": {
                "id": thread_id,
                "slug": row["thread_slug"],
                "title": row["thread_title"],
                "source_path": row["thread_path"],
                "source": row["thread_source"] or "",
                "user_id": row["thread_user_id"],
                "is_user_notebook": (
                    (row["thread_source"] or "") == "user"
                    or (_load(row["thread_meta"], {}) or {}).get("type") == "user_notebook"
                ),
            },
            "user_id": row["section_user_id"] or row["thread_user_id"],
            "section": None if is_thread else {
                "id": section_id,
                "slug": row["section_slug"],
                "title": row["section_title"],
                "position": meta.get("position", row["position"]),
            },
        }, matched)

    # Manual notes and seed examples are not in sefirot_ref_index; their
    # anchors live in the node JSON.  Keep them in the same verse signal.
    for row in c.execute("SELECT * FROM sefirot_nodes WHERE archived=0").fetchall():
        node = _node_dict(row)
        if not _visible(node, user_id):
            continue
        if node.get("kind") in ("study", "section"):
            continue
        matched = [w for w in wanted
                   if any(_ref_matches(x, w) for x in node.get("refs") or [])]
        if not matched:
            continue
        others = [x for x in node.get("refs") or []
                  if not any(_ref_matches(x, w) for w in wanted)]
        thread = _thread_compact(_thread_for_node(c, node))
        add_hit({
            "node_id": node["id"],
            "title": node["title"],
            "kind": node.get("kind", "note"),
            "scope": "notebook",
            "body": node.get("body") or "",
            "source": node.get("source") or "",
            "source_path": node.get("source_path") or "",
            "refs": node.get("refs") or [],
            "ref_labels": node.get("ref_labels") or [],
            "other_refs": others,
            "other_ref_labels": [_ref_display(x) for x in others],
            "matched_refs": matched,
            "thread": thread,
            "section": None,
            "confidence": node.get("confidence") or "",
            "tags": node.get("tags") or [],
            "user_id": node.get("user_id"),
        }, matched)

    # Layer 2 is the notebook's own cross-reference signal: a note can be
    # personally linked to a verse without quoting that verse in its body.
    linked_sql = (
        "SELECT l.id AS link_id,l.to_ref AS link_ref,l.relation AS link_relation,"
        "l.weight AS link_weight,l.note AS link_note,n.* "
        "FROM sefirot_links l JOIN sefirot_nodes n ON n.id=l.from_node "
        "WHERE l.to_ref IS NOT NULL AND n.archived=0"
    )
    linked_args = []
    if user_id:
        linked_sql += " AND (n.user_id IS NULL OR n.user_id=?)"
        linked_args.append(user_id)
    linked_rows = c.execute(linked_sql, linked_args).fetchall()
    for row in linked_rows:
        link_matches = [w for w in wanted if _ref_matches(row["link_ref"], w)]
        if not link_matches:
            continue
        node_id = int(row["id"])
        link = {
            "id": row["link_id"],
            "ref": row["link_ref"],
            "label": _ref_display(row["link_ref"]),
            "relation": row["link_relation"] or "see-also",
            "weight": row["link_weight"],
            "note": row["link_note"] or "",
        }
        current = hits.get(node_id)
        if current is not None:
            for ref in link_matches:
                if ref not in current["matched_refs"]:
                    current["matched_refs"].append(ref)
            current.setdefault("links", []).append(link)
            if link["ref"] not in current.setdefault("linked_refs", []):
                current["linked_refs"].append(link["ref"])
                current.setdefault("link_labels", []).append(link["label"])
            continue
        node = _node_dict(row)
        others = [x for x in node.get("refs") or []
                  if not any(_ref_matches(x, w) for w in wanted)]
        thread = _thread_compact(_thread_for_node(c, node))
        hits[node_id] = {
            "node_id": node_id,
            "title": node["title"],
            "kind": node.get("kind", "note"),
            "scope": (
                "thread" if node.get("kind") == "study"
                else "section" if node.get("kind") == "section"
                else "notebook"
            ),
            "body": node.get("body") or "",
            "source": node.get("source") or "",
            "source_path": node.get("source_path") or "",
            "refs": node.get("refs") or [],
            "ref_labels": node.get("ref_labels") or [],
            "other_refs": others,
            "other_ref_labels": [_ref_display(x) for x in others],
            "matched_refs": list(link_matches),
            "links": [link],
            "linked_refs": [link["ref"]],
            "link_labels": [link["label"]],
            "thread": thread,
            "section": None,
            "confidence": node.get("confidence") or "",
            "tags": node.get("tags") or [],
            "user_id": node.get("user_id"),
        }

    ordered = sorted(
        hits.values(),
        key=lambda x: (
            (x.get("thread") or {}).get("title") or "",
            x.get("scope") or "",
            (x.get("section") or {}).get("position") or 0,
            x["node_id"],
        ),
    )
    return ordered[:max(1, int(limit))]


def mesh(ref: str, limit: int = 100, depth: int = 1, conn=None,
         user_id: str | None = None) -> dict:
    """Trace a verse through Bible cross-references and notebook memories.

    The verse is the signal.  Sections and study threads are only containers:
    they tell the agent where a memory lives, not what it means.  At each verse
    node the result carries the verse text, every notebook memory anchored or
    personally linked to it, and the ranked Bible cross-references that lead to
    neighboring verses.

    When ``user_id`` is set, only that user's notes and notebooks plus shared
    (NULL-owner) studies/seeds are attached.
    """
    c = _c(conn)
    _ensure_thread_schema(c)
    try:
        wanted = canon_refs([ref])
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if not wanted:
        return {"ok": False, "error": "a Bible reference is required"}
    limit = max(1, min(int(limit), 500))
    depth = max(0, min(int(depth), 3))
    rows = _mesh_candidates(c, wanted, user_id=user_id)
    occurrences: dict[tuple, dict] = {}
    for row in rows:
        matched = [w for w in wanted if _ref_matches(row["ref"], w)]
        if not matched:
            continue
        section_id = int(row["section_id"])
        thread_id = int(row["thread_id"])
        key = (thread_id, section_id)
        section_refs = _load(row["section_refs"], [])
        meta = _load(row["section_meta"], {})
        item = occurrences.get(key)
        if item is None:
            scope = "thread" if section_id == thread_id else "section"
            item = {
                "thread": {
                    "id": thread_id,
                    "slug": row["thread_slug"],
                    "title": row["thread_title"],
                    "source_path": row["thread_path"],
                },
                "section": {
                    "id": section_id,
                    "slug": row["section_slug"],
                    "title": row["section_title"],
                    "position": meta.get("position", row["position"]),
                    "body": row["section_body"] or "",
                    "scope": scope,
                    "refs": section_refs,
                    "ref_labels": [_ref_display(x) for x in section_refs],
                },
                "matched_refs": [],
                "raw": [],
                "other_refs": [],
                "other_ref_labels": [],
            }
            occurrences[key] = item
        if row["ref"] not in item["matched_refs"]:
            item["matched_refs"].append(row["ref"])
        if row["raw"] and row["raw"] not in item["raw"]:
            item["raw"].append(row["raw"])
        others = [
            x for x in section_refs
            if not any(_ref_matches(x, w) for w in wanted)
        ]
        if others:
            item["other_refs"] = others
            item["other_ref_labels"] = [_ref_display(x) for x in others]
            item["section"]["other_refs"] = others
            item["section"]["other_ref_labels"] = item["other_ref_labels"]
    ordered = sorted(
        occurrences.values(),
        key=lambda x: (x["thread"]["title"] or "", x["section"].get("position") or 0,
                       x["section"]["id"]),
    )[:limit]
    grouped: dict[int, dict] = {}
    for item in ordered:
        group = grouped.setdefault(item["thread"]["id"], {
            "thread": item["thread"], "sections": [],
        })
        group["sections"].append(item["section"])

    # The primary signal: a small verse graph.  Start at the requested
    # reference(s), attach every notebook memory, then follow the ranked Bible
    # cross-references outward.  Section/thread names stay as labels only.
    start_refs = wanted[:max(1, min(len(wanted), 20))]
    max_verses = max(1, min(limit, 100))
    xref_limit = max(1, min(limit, 12))
    note_limit = max(1, min(limit, 50))
    verses: list[dict] = []
    edges: list[dict] = []
    edge_seen: set[tuple[str, str]] = set()
    seen: set[str] = set()
    queue: list[tuple[str, int]] = [(item, 0) for item in start_refs]
    while queue and len(verses) < max_verses:
        current_ref, current_depth = queue.pop(0)
        if current_ref in seen:
            continue
        seen.add(current_ref)
        verse = _verse_record(c, current_ref)
        verse["depth"] = current_depth
        verse["notes"] = _notebook_hits(c, [current_ref], limit=note_limit,
                                         user_id=user_id)
        verse["cross_refs"] = (
            _bible_crossrefs(c, current_ref, limit=xref_limit)
            if current_depth < depth else []
        )
        for xref in verse["cross_refs"]:
            edge_key = (current_ref, xref["ref"])
            if edge_key not in edge_seen:
                edge_seen.add(edge_key)
                edges.append({
                    "from": current_ref,
                    "from_label": _ref_display(current_ref),
                    "to": xref["ref"],
                    "to_label": xref["label"],
                    "kind": "bible-crossref",
                    "votes": xref["votes"],
                    "source": xref["source"],
                })
            if xref["ref"] not in seen:
                queue.append((xref["ref"], current_depth + 1))
        verses.append(verse)

    graph_thread_count = len({
        note["thread"]["id"]
        for verse in verses
        for note in verse["notes"]
        if note.get("thread") and note["thread"].get("id")
    })
    graph_note_count = len({
        note["node_id"] for verse in verses for note in verse["notes"]
    })
    return {
        "ok": True,
        "primary": "verses",
        "ref": wanted[0] if len(wanted) == 1 else ref,
        "ref_label": " ".join(str(ref).split()),
        "matched_refs": wanted,
        "count": len(ordered),
        "thread_count": len(grouped),
        "threads": list(grouped.values()),
        "occurrences": ordered,
        "verse": verses[0] if verses else None,
        "verses": verses,
        "edges": edges,
        "depth": depth,
        "note_count": sum(len(v["notes"]) for v in verses),
        "graph_note_count": graph_note_count,
        "graph_thread_count": graph_thread_count,
        "cross_ref_count": len(edges),
        "user_id": user_id,
        "hint": (
            "`verses` and `edges` are the primary verse graph; sections and "
            "study threads are only labels for where a memory lives. "
            "`occurrences` and `threads` are the older section index kept for "
            "compatibility. Follow `cross_refs` and the verse `notes`, use "
            "`levi sefirot show <id>` to open a memory, or `levi sefirot trace` "
            "to see its whole study context."
        ),
    }


# ── Layer 2: personal cross-reference links ──────────────────────────


def _link_by_id(c, link_id: int) -> dict | None:
    row = c.execute(
        "SELECT l.*, f.title AS from_title, f.slug AS from_slug, "
        "n.title AS to_title, n.slug AS to_slug "
        "FROM sefirot_links l "
        "LEFT JOIN sefirot_nodes f ON f.id=l.from_node "
        "LEFT JOIN sefirot_nodes n ON n.id=l.to_node WHERE l.id=?", (link_id,)
    ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["direction"] = "out"
    d["target_type"] = "node" if d.get("to_node") else "ref"
    d["target_label"] = d.get("to_title") or _ref_display(d.get("to_ref") or "")
    d["to_ref_label"] = _ref_display(d["to_ref"]) if d.get("to_ref") else ""
    return d


def add_link(from_node, to_node=None, to_ref: str | None = None,
             relation: str = "see-also", note: str = "", weight: float = 1.0,
             source: str = "levi", conn=None, user_id: str | None = None) -> dict:
    """Add one personal cross-reference (Layer 2) to a Layer 1 note.

    Exactly one of ``to_node`` or ``to_ref`` must be supplied.
    """
    c = _c(conn)
    _ensure_thread_schema(c)
    src = _get_node(c, from_node)
    if not src or not _visible(src, user_id):
        raise ValueError(f"from note not found: {from_node}")
    has_node = to_node not in (None, "", 0, "0")
    has_ref = bool(str(to_ref).strip()) if to_ref is not None else False
    if has_node == has_ref:
        raise ValueError("supply exactly one of to_node or to_ref")
    relation = (relation or "see-also").strip() or "see-also"
    weight = max(0.0, min(float(weight), 1.0))
    target_node = None
    target_ref = None
    if has_node:
        target_node = _get_node(c, to_node)
        if not target_node or not _visible(target_node, user_id):
            raise ValueError(f"target note not found: {to_node}")
    else:
        refs = canon_refs([to_ref])
        if len(refs) != 1 or "-" in refs[0]:
            raise ValueError("to_ref must be one verse or one chapter")
        target_ref = refs[0]
    if target_node and target_node["id"] == src["id"]:
        raise ValueError("a note cannot link to itself")
    if target_node:
        existing = c.execute(
            "SELECT id FROM sefirot_links WHERE from_node=? AND to_node=? AND relation=?",
            (src["id"], target_node["id"], relation),
        ).fetchone()
    else:
        existing = c.execute(
            "SELECT id FROM sefirot_links WHERE from_node=? AND to_ref=? AND relation=?",
            (src["id"], target_ref, relation),
        ).fetchone()
    if existing:
        c.execute(
            "UPDATE sefirot_links SET note=?, weight=?, source=? WHERE id=?",
            (note or "", weight, source or "levi", existing["id"]),
        )
        link_id = existing["id"]
    else:
        cur = c.execute(
            "INSERT INTO sefirot_links(from_node,to_node,to_ref,relation,note,weight,source) "
            "VALUES(?,?,?,?,?,?,?)",
            (src["id"], target_node["id"] if target_node else None,
             target_ref, relation, note or "", weight, source or "levi"),
        )
        link_id = cur.lastrowid
    c.commit()
    return _link_by_id(c, link_id)


def delete_link(link_id: int, conn=None, user_id: str | None = None) -> dict:
    c = _c(conn)
    link = _link_by_id(c, int(link_id))
    if not link:
        raise ValueError(f"link not found: {link_id}")
    source = _get_node(c, link["from_node"])
    if not _visible(source, user_id):
        raise ValueError(f"link not found: {link_id}")
    c.execute("DELETE FROM sefirot_links WHERE id=?", (int(link_id),))
    c.commit()
    return {"deleted": int(link_id), "from_node": link["from_node"],
            "target": link.get("target_label") or link.get("to_ref") or ""}


def unlink(link_id: int, conn=None, user_id: str | None = None) -> dict:
    """User-facing alias for deleting one personal cross-reference."""
    return delete_link(link_id, conn=conn, user_id=user_id)


# ── Recall and trace ─────────────────────────────────────────────────


def _headers(c, text: str, kind: str | None, limit: int,
             user_id: str | None = None) -> dict[int, dict]:
    """Direct search hits, keyed by node id."""
    hits: dict[int, dict] = {}
    if not (text or "").strip():
        return hits
    expr = query._fts_query(text)
    sql = (
        "SELECT f.node_id, bm25(sefirot_fts) AS rank, "
        "snippet(sefirot_fts, 2, '[', ']', '…', 24) AS snippet "
        "FROM sefirot_fts f JOIN sefirot_nodes n ON n.id=f.node_id "
        "WHERE sefirot_fts MATCH ? AND n.archived=0"
    )
    args = [expr]
    if kind:
        sql += " AND n.kind=?"
        args.append(kind)
    if user_id:
        sql += " AND (n.user_id IS NULL OR n.user_id=?)"
        args.append(user_id)
    sql += " ORDER BY rank LIMIT ?"
    args.append(max(1, min(int(limit) * 3, 300)))
    try:
        rows = c.execute(sql, args).fetchall()
    except sqlite3.OperationalError:
        rows = []
    if not rows:
        like = f"%{text.strip()}%"
        sql = (
            "SELECT id AS node_id, 0.0 AS rank, substr(body,1,280) AS snippet "
            "FROM sefirot_nodes WHERE archived=0 AND (title LIKE ? OR body LIKE ? OR tags LIKE ?)"
        )
        args = [like, like, like]
        if kind:
            sql += " AND kind=?"
            args.append(kind)
        if user_id:
            sql += " AND (user_id IS NULL OR user_id=?)"
            args.append(user_id)
        sql += " ORDER BY updated DESC LIMIT ?"
        args.append(max(1, min(int(limit) * 3, 300)))
        rows = c.execute(sql, args).fetchall()
    for row in rows:
        nid = int(row["node_id"])
        rank = float(row["rank"] or 0.0)
        hits[nid] = {
            "score": 3.0 + 1.0 / (1.0 + abs(rank)),
            "matched_by": "fts",
            "snippet": row["snippet"] or "",
            "rank": rank,
        }
    return hits


def recall(text: str = "", ref=None, depth: int = 1, limit: int = 20,
           kind: str | None = None, tag: str | None = None, conn=None,
           user_id: str | None = None) -> dict:
    """Search the notebook and expand a small study tree through its links.

    ``text`` does full-text search.  ``ref`` finds notes anchored or personally
    linked to a Bible reference.  Both can be supplied; direct hits are expanded
    outward through Layer 2 links and parent/child notes up to ``depth``.
    ``user_id`` limits personal notes to that user while keeping shared studies.
    """
    c = _c(conn)
    _ensure_thread_schema(c)
    text = text or ""
    limit = max(1, min(int(limit), 100))
    depth = max(0, min(int(depth), 5))
    wanted_refs = []
    if ref:
        if isinstance(ref, (list, tuple, set)):
            for r in ref:
                wanted_refs.extend(canon_refs([r]))
        else:
            wanted_refs.extend(canon_refs([ref]))
    wanted_refs = list(dict.fromkeys(wanted_refs))

    direct = _headers(c, text, kind, limit, user_id=user_id)
    if wanted_refs:
        for row in c.execute("SELECT * FROM sefirot_nodes WHERE archived=0").fetchall():
            n = _node_dict(row)
            if not _visible(n, user_id):
                continue
            if kind and n["kind"] != kind:
                continue
            if tag and tag not in n["tags"]:
                continue
            if any(_ref_matches(r, w) for r in n["refs"] for w in wanted_refs):
                item = direct.get(n["id"], {"score": 0.0, "matched_by": "", "snippet": ""})
                item["score"] = max(item["score"], 4.0)
                item["matched_by"] = (item["matched_by"] + "+ref").strip("+") if item["matched_by"] else "ref"
                direct[n["id"]] = item
        # Layer 2 links are explicit verse anchors too.  Include notes that
        # point at the wanted reference without quoting it in their body.
        link_sql = (
            "SELECT l.from_node,l.to_ref,n.kind,n.tags,n.user_id FROM sefirot_links l "
            "JOIN sefirot_nodes n ON n.id=l.from_node "
            "WHERE l.to_ref IS NOT NULL AND n.archived=0"
        )
        link_args = []
        if user_id:
            link_sql += " AND (n.user_id IS NULL OR n.user_id=?)"
            link_args.append(user_id)
        for row in c.execute(link_sql, link_args).fetchall():
            if not any(_ref_matches(row["to_ref"], w) for w in wanted_refs):
                continue
            if kind and row["kind"] != kind:
                continue
            if tag and tag not in _load(row["tags"], []):
                continue
            nid = int(row["from_node"])
            item = direct.get(nid, {"score": 0.0, "matched_by": "", "snippet": ""})
            item["score"] = max(item["score"], 3.5)
            item["matched_by"] = (item["matched_by"] + "+link").strip("+") if item["matched_by"] else "link"
            direct[nid] = item

    if not direct and not (text.strip() or wanted_refs):
        for n in list_nodes(kind=kind, tag=tag, limit=limit, conn=c, user_id=user_id):
            direct[n["id"]] = {"score": 0.1, "matched_by": "recent", "snippet": ""}

    if not direct and text.strip():
        # A second safety net: search titles and tags even if FTS syntax fails.
        like = f"%{text.strip()}%"
        fallback_sql = (
            "SELECT id FROM sefirot_nodes WHERE archived=0 "
            "AND (title LIKE ? OR tags LIKE ?)"
        )
        fallback_args = [like, like]
        if user_id:
            fallback_sql += " AND (user_id IS NULL OR user_id=?)"
            fallback_args.append(user_id)
        fallback_sql += " LIMIT ?"
        fallback_args.append(limit)
        for row in c.execute(fallback_sql, fallback_args):
            direct[int(row["id"])] = {"score": 0.5, "matched_by": "like", "snippet": ""}

    if not direct:
        return {"query": text, "ref": ref, "depth": depth, "nodes": [], "edges": [],
                "paths": [], "count": 0,
                "hint": "Nothing matched. Try a shorter phrase or a Bible reference."}

    direct_ids = sorted(direct, key=lambda nid: (-direct[nid]["score"], nid))
    direct_ids = direct_ids[:limit]

    nodes: dict[int, dict] = {}
    edges: dict[int, dict] = {}
    best_depth: dict[int, int] = {}
    queue = []
    for nid in direct_ids:
        queue.append((nid, 0, [nid], direct[nid]["score"], direct[nid]["matched_by"],
                      direct[nid].get("snippet", "")))
    max_nodes = max(limit * 3, 15)

    while queue and len(nodes) < max_nodes:
        nid, d, path, score, how, snippet = queue.pop(0)
        if nid in best_depth and best_depth[nid] <= d:
            continue
        row = c.execute("SELECT * FROM sefirot_nodes WHERE id=? AND archived=0", (nid,)).fetchone()
        if not row:
            continue
        n = _node_dict(row)
        if not _visible(n, user_id):
            continue
        if kind and n["kind"] != kind:
            continue
        if tag and tag not in n["tags"]:
            continue
        n["depth"] = d
        n["path"] = path
        n["path_titles"] = [(_basic_node(c, p) or {}).get("title", "") for p in path]
        n["score"] = round(float(score), 3)
        n["matched_by"] = how
        if snippet:
            n["snippet"] = snippet
        thread = _thread_for_node(c, n)
        if thread and thread["id"] != n["id"]:
            n["thread"] = _thread_compact(thread)
        n["links"] = _out_links(c, nid, user_id=user_id)
        nodes[nid] = n
        best_depth[nid] = d
        for link in n["links"]:
            edges[link["id"]] = link
        if d >= depth:
            continue
        for link in n["links"]:
            if link.get("to_node"):
                queue.append((int(link["to_node"]), d + 1, path + [int(link["to_node"])],
                              score * 0.6, "graph", ""))
        for child in _children(c, nid, user_id=user_id):
            child_id = child["id"]
            edge_id = None
            edges[("child", nid, child_id)] = {
                "id": None, "from_node": nid, "to_node": child_id,
                "to_ref": None, "relation": "child", "note": "parent/child notebook tree",
                "weight": 1.0, "direction": "out", "target_type": "node",
                "target_label": child["title"], "synthetic": True,
            }
            queue.append((child_id, d + 1, path + [child_id], score * 0.5, "graph", ""))

    ordered = sorted(nodes.values(), key=lambda n: (
        0 if n["matched_by"] in ("fts", "ref", "fts+ref", "recent", "like") else 1,
        -n["score"], n["depth"], n["id"],
    ))
    paths = [{"node_id": n["id"], "title": n["title"], "path": n["path"]} for n in ordered]
    return {
        "query": text,
        "ref": ref,
        "depth": depth,
        "user_id": user_id,
        "nodes": ordered,
        "edges": list(edges.values()),
        "paths": paths,
        "count": len(ordered),
        "hint": "Use `levi sefirot trace <id> --depth 3` to retrace a path, or `levi sefirot link` to add a personal cross-reference.",
    }


def trace(node, depth: int = 3, conn=None, user_id: str | None = None) -> dict:
    """Retrace the engram tree from a Layer 1 note."""
    c = _c(conn)
    _ensure_thread_schema(c)
    root = _get_node(c, node)
    if not root or not _visible(root, user_id):
        return {"error": f"note not found: {node}"}
    depth = max(0, min(int(depth), 6))
    nodes: dict[int, dict] = {}
    edges: dict[object, dict] = {}
    paths: list[dict] = []
    queue = [(root["id"], 0, [root["id"]])]
    while queue:
        nid, d, path = queue.pop(0)
        if nid in nodes and nodes[nid]["depth"] <= d:
            continue
        row = c.execute("SELECT * FROM sefirot_nodes WHERE id=?", (nid,)).fetchone()
        if not row:
            continue
        n = _node_dict(row)
        if not _visible(n, user_id):
            continue
        n["depth"] = d
        n["path"] = path
        n["path_titles"] = [(_basic_node(c, p) or {}).get("title", "") for p in path]
        thread = _thread_for_node(c, n)
        if thread and thread["id"] != n["id"]:
            n["thread"] = _thread_compact(thread)
        n["links"] = _out_links(c, nid, user_id=user_id)
        n["children"] = _children(c, nid, user_id=user_id)
        nodes[nid] = n
        paths.append({"node_id": nid, "title": n["title"], "path": path})
        for ref in n.get("refs") or []:
            edges[("ref", nid, ref)] = {
                "id": None, "from_node": nid, "to_node": None, "to_ref": ref,
                "relation": "anchor", "note": "scripture reference extracted from the study",
                "weight": 0.8, "direction": "out", "target_type": "ref",
                "target_label": _ref_display(ref), "synthetic": True,
            }
        for link in n["links"]:
            edges[link["id"]] = link
            if link.get("to_node") and d < depth:
                queue.append((int(link["to_node"]), d + 1, path + [int(link["to_node"])]))
        for child in n["children"]:
            cid = child["id"]
            edges[("child", nid, cid)] = {
                "id": None, "from_node": nid, "to_node": cid, "to_ref": None,
                "relation": "child", "note": "parent/child notebook tree",
                "weight": 1.0, "direction": "out", "target_type": "node",
                "target_label": child["title"], "synthetic": True,
            }
            if d < depth:
                queue.append((cid, d + 1, path + [cid]))
    refs = [e for e in edges.values() if e.get("to_ref")]
    root_thread = _thread_for_node(c, root)
    return {
        "root": {"id": root["id"], "slug": root["slug"], "title": root["title"],
                 "thread": _thread_compact(root_thread)},
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "paths": paths,
        "refs": refs,
        "count": len(nodes),
        "depth": depth,
    }


def _graph_neighbors(c, node_id: int,
                     user_id: str | None = None) -> list[tuple[int, dict, str]]:
    """Neighbors for path-finding, treating links as a two-way study graph.

    A Layer 2 link is directional in its meaning, but a person asking "how are
    these two notes connected?" usually wants to follow it in either direction.
    The returned traversal flag records which way the path went.
    """
    out: list[tuple[int, dict, str]] = []
    node = _get_node(c, node_id)
    for link in _out_links(c, node_id, user_id=user_id):
        if link.get("to_node"):
            out.append((int(link["to_node"]), link, "out"))
    for link in _in_links(c, node_id, user_id=user_id):
        if link.get("from_node"):
            out.append((int(link["from_node"]), link, "in"))
    if node and node.get("parent_id"):
        parent = _get_node(c, node["parent_id"])
        if parent and _visible(parent, user_id):
            out.append((parent["id"], {
                "id": None, "from_node": parent["id"], "to_node": node_id,
                "to_ref": None, "relation": "parent", "note": "parent/child notebook tree",
                "weight": 1.0, "target_label": parent["title"], "synthetic": True,
            }, "in"))
    for child in _children(c, node_id, user_id=user_id):
        out.append((child["id"], {
            "id": None, "from_node": node_id, "to_node": child["id"], "to_ref": None,
            "relation": "child", "note": "parent/child notebook tree",
            "weight": 1.0, "target_label": child["title"], "synthetic": True,
        }, "out"))
    return out


def find_path(from_node, to_node, max_depth: int = 6, conn=None,
              user_id: str | None = None) -> dict:
    """Find the shortest visible connection between two Layer 1 notes.

    Links are followed in both directions, and parent/child notebook edges are
    included.  The return value keeps every traversed edge so the connection
    can be retraced instead of becoming a mysterious yes/no answer.
    """
    c = _c(conn)
    _ensure_thread_schema(c)
    source = _get_node(c, from_node)
    target = _get_node(c, to_node)
    if not source or not _visible(source, user_id):
        return {"ok": False, "error": f"note not found: {from_node}"}
    if not target or not _visible(target, user_id):
        return {"ok": False, "error": f"note not found: {to_node}"}
    max_depth = max(1, min(int(max_depth), 12))
    start, goal = source["id"], target["id"]
    if start == goal:
        return {"ok": True, "from": {"id": start, "title": source["title"]},
                "to": {"id": goal, "title": target["title"]}, "path": [start],
                "labels": [source["title"]], "edges": [], "length": 0}
    queue = [(start, [start], [])]
    seen = {start}
    while queue:
        nid, path, edges = queue.pop(0)
        if len(edges) >= max_depth:
            continue
        for neighbor, edge, traversal in _graph_neighbors(c, nid, user_id=user_id):
            if neighbor in seen:
                continue
            seen.add(neighbor)
            item = dict(edge)
            item["traversal"] = traversal
            item["step_from"] = nid
            item["step_to"] = neighbor
            new_path = path + [neighbor]
            new_edges = edges + [item]
            if neighbor == goal:
                labels = [(_basic_node(c, p) or {}).get("title", "") for p in new_path]
                return {
                    "ok": True,
                    "from": {"id": start, "title": source["title"]},
                    "to": {"id": goal, "title": target["title"]},
                    "path": new_path,
                    "labels": labels,
                    "edges": new_edges,
                    "length": len(new_edges),
                }
            queue.append((neighbor, new_path, new_edges))
    return {"ok": False, "from": {"id": start, "title": source["title"]},
            "to": {"id": goal, "title": target["title"]}, "path": [], "labels": [],
            "edges": [], "length": None,
            "error": f"no connection within {max_depth} links"}


def review(limit: int = 10, conn=None, user_id: str | None = None) -> dict:
    """Return a small, honest review queue for the notebook."""
    c = _c(conn)
    _ensure_thread_schema(c)
    limit = max(1, min(int(limit), 100))
    rows = c.execute("SELECT * FROM sefirot_nodes WHERE archived=0").fetchall()
    confidence_rank = {"seed": 0, "exploratory": 1, "working": 2, "settled": 3}
    out = []
    for row in rows:
        n = _node_dict(row)
        if not _visible(n, user_id):
            continue
        is_study = n.get("kind") == "study"
        is_section = n.get("kind") == "section"
        link_count = c.execute(
            "SELECT COUNT(*) FROM sefirot_links WHERE from_node=?", (n["id"],)
        ).fetchone()[0]
        thread = _thread_for_node(c, n)
        if thread and thread["id"] != n["id"]:
            n["thread"] = _thread_compact(thread)
        why = []
        if n.get("source") == "seed":
            why.append("starter example — make it yours")
        if n.get("confidence") in ("seed", "exploratory"):
            why.append("not settled")
        if n.get("kind") == "question":
            why.append("open question")
        if is_study:
            try:
                section_count = c.execute(
                    "SELECT COUNT(*) FROM sefirot_nodes WHERE parent_id=? AND kind='section' AND archived=0",
                    (n["id"],),
                ).fetchone()[0]
                ref_count = c.execute(
                    "SELECT COUNT(*) FROM sefirot_ref_index WHERE thread_id=?", (n["id"],)
                ).fetchone()[0]
            except sqlite3.OperationalError:
                section_count, ref_count = 0, 0
            n["section_count"] = section_count
            n["ref_count"] = ref_count
            if section_count == 0:
                why.append("study has no ## sections")
            if ref_count == 0:
                why.append("study has no scripture references")
        elif not n.get("refs"):
            why.append("no scripture anchor")
        if not (is_study or is_section) and link_count == 0:
            why.append("no personal links")
        if not (n.get("body") or "").strip():
            why.append("empty body")
        if not why:
            why.append("working note — keep refining")
        n["link_count"] = link_count
        n["review_why"] = why
        n["review_score"] = (
            confidence_rank.get(n.get("confidence"), 2) * 10
            + (0 if n.get("kind") == "question" else 1)
            + (0 if not n.get("refs") and not is_study else 1)
            + (0 if link_count == 0 and not (is_study or is_section) else 1)
            + (0 if (n.get("body") or "").strip() else 1)
        )
        out.append(n)
    out.sort(key=lambda n: (n["review_score"], n.get("updated") or "", n["id"]))
    return {"notes": out[:limit], "count": len(out),
            "hint": "Open one with `levi sefirot show <id>`, then refine it or add a link."}


def for_verse(vid: str, depth: int = 1, limit: int = 5, conn=None,
              user_id: str | None = None) -> dict:
    """Convenience hook used by the context bundle."""
    try:
        return recall(ref=vid, depth=depth, limit=limit, conn=conn, user_id=user_id)
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            return {"nodes": [], "edges": [], "paths": [], "count": 0}
        raise


def to_markdown(result: dict, max_nodes: int = 8) -> str:
    """Compact Markdown view of a recall/trace result for prompts and CLI."""
    nodes = (result or {}).get("nodes") or []
    if not nodes:
        return ""
    out = ["## Sefirot — Levi's notebook"]
    for n in nodes[:max_nodes]:
        refs = ", ".join(n.get("ref_labels") or [])
        line = f"- **#{n['id']} {n['title']}** ({n.get('kind','')}, {n.get('confidence','')})"
        if n.get("thread") and n["thread"].get("id") != n["id"]:
            line += f" — in **{n['thread']['title']}**"
        if refs:
            line += f" — {refs}"
        out.append(line)
        body = (n.get("body") or "").strip()
        if body:
            out.append(f"  {body[:600]}")
        for link in (n.get("links") or [])[:8]:
            target = link.get("target_label") or link.get("to_ref_label") or ""
            note = (link.get("note") or "").strip()
            extra = f" — {note[:180]}" if note else ""
            link_id = f"#{link['id']} " if link.get("id") else ""
            out.append(f"  - {link_id}{link.get('relation','see-also')} → {target}{extra}")
    return "\n".join(out)


def export_mermaid(node, depth: int = 3, conn=None, user_id: str | None = None) -> str:
    data = trace(node, depth=depth, conn=conn, user_id=user_id)
    if "error" in data:
        return f"%% {data['error']}"
    lines = ["graph TD"]
    for n in data["nodes"]:
        label = (n["title"] or "").replace('"', "'")
        lines.append(f'  N{n["id"]}["{n["id"]}: {label}"]')
    for e in data["edges"]:
        if e.get("to_node"):
            rel = (e.get("relation") or "link").replace('"', "'")
            lines.append(f'  N{e["from_node"]} -->|{rel}| N{e["to_node"]}')
        elif e.get("to_ref"):
            ref = (e.get("to_ref_label") or e.get("to_ref") or "").replace('"', "'")
            lines.append(f'  N{e["from_node"]} -.->|{e.get("relation","ref")}| R{e["id"]}["{ref}"]')
    return "\n".join(lines)


def export_markdown(node=None, limit: int = 500, conn=None,
                    user_id: str | None = None) -> str:
    """A readable export of one note, one study, or the active notebook."""
    c = _c(conn)
    if node:
        current = show(node, conn=c, user_id=user_id)
        if not current:
            return f"Not found: {node}"
        roots = [current]
        orphans = []
    else:
        listed = list_nodes(limit=limit, conn=c, user_id=user_id)
        listed_ids = {n["id"] for n in listed}
        roots = [show(n["id"], conn=c, user_id=user_id)
                 for n in listed if n.get("kind") != "section"]
        roots = [n for n in roots if n]
        orphans = [show(n["id"], conn=c, user_id=user_id) for n in listed
                   if n.get("kind") == "section" and n.get("parent_id") not in listed_ids]
        orphans = [n for n in orphans if n]
    s = stats(conn=c)
    out = ["# Sefirot notebook", ""]
    out.append(
        f"_{s['nodes']} active entries, {s.get('threads', 0)} study thread(s), "
        f"{s.get('sections', 0)} section(s), {s.get('ref_occurrences', 0)} indexed "
        f"reference occurrence(s), {s['links']} personal link(s). "
        "Seed notes are examples, not doctrine._"
    )
    out.append("")

    def render_meta(n, level=2):
        refs = ", ".join(n.get("ref_labels") or []) or "—"
        tags = ", ".join(n.get("tags") or []) or "—"
        out.append(f"{'#' * level} #{n['id']} {n['title']}")
        out.append("")
        out.append(f"- slug: `{n['slug']}`")
        out.append(f"- kind: {n.get('kind','')}; confidence: {n.get('confidence','')}; "
                   f"source: {n.get('source','')}")
        if n.get("source_path"):
            out.append(f"- source: `{n['source_path']}`")
        out.append(f"- refs: {refs}")
        out.append(f"- tags: {tags}")
        if n.get("parent"):
            out.append(f"- parent: #{n['parent']['id']} {n['parent']['title']}")
        if n.get("thread") and n["thread"].get("id") != n["id"]:
            out.append(f"- study: #{n['thread']['id']} {n['thread']['title']}")
        out.append("")
        if n.get("body"):
            out.append(n["body"].strip())
            out.append("")
        if n.get("links"):
            out.append("### Personal cross-references")
            for link in n["links"]:
                target = link.get("target_label") or link.get("to_ref_label") or ""
                note = (link.get("note") or "").strip()
                extra = f" — {note}" if note else ""
                out.append(f"- #{link['id']} {link.get('relation','see-also')} → {target}{extra}")
            out.append("")

    for n in roots:
        if n.get("kind") == "study":
            render_meta(n, 2)
            children = n.get("children") or _children(c, n["id"])
            if children:
                out.append("### Sections")
                out.append("")
            for child in children:
                render_meta(child, 4)
        else:
            render_meta(n, 2)
    for n in orphans:
        render_meta(n, 2)
    return "\n".join(out).rstrip() + "\n"


# ── Stats and seed data ──────────────────────────────────────────────


def stats(conn=None) -> dict:
    c = _c(conn)
    def one(sql, *args):
        try:
            return c.execute(sql, args).fetchone()[0]
        except Exception:
            return 0
    by_kind = {r[0]: r[1] for r in c.execute(
        "SELECT kind, COUNT(*) FROM sefirot_nodes WHERE archived=0 GROUP BY kind ORDER BY kind")}
    by_confidence = {r[0]: r[1] for r in c.execute(
        "SELECT confidence, COUNT(*) FROM sefirot_nodes WHERE archived=0 GROUP BY confidence ORDER BY confidence")}
    by_source = {r[0]: r[1] for r in c.execute(
        "SELECT source, COUNT(*) FROM sefirot_nodes WHERE archived=0 GROUP BY source ORDER BY source")}
    return {
        "nodes": one("SELECT COUNT(*) FROM sefirot_nodes WHERE archived=0"),
        "archived": one("SELECT COUNT(*) FROM sefirot_nodes WHERE archived=1"),
        "links": one("SELECT COUNT(*) FROM sefirot_links"),
        "ref_links": one("SELECT COUNT(*) FROM sefirot_links WHERE to_ref IS NOT NULL"),
        "node_links": one("SELECT COUNT(*) FROM sefirot_links WHERE to_node IS NOT NULL"),
        "fts": one("SELECT COUNT(*) FROM sefirot_fts"),
        "threads": one("SELECT COUNT(*) FROM sefirot_nodes WHERE archived=0 AND kind='study'"),
        "sections": one("SELECT COUNT(*) FROM sefirot_nodes WHERE archived=0 AND kind='section'"),
        "ref_occurrences": one("SELECT COUNT(*) FROM sefirot_ref_index"),
        "user_notebooks": one(
            "SELECT COUNT(*) FROM sefirot_nodes WHERE archived=0 AND kind='study' AND source='user'"
        ),
        "user_notes": one(
            "SELECT COUNT(*) FROM sefirot_nodes WHERE archived=0 AND user_id IS NOT NULL"
        ),
        "users": one(
            "SELECT COUNT(DISTINCT user_id) FROM sefirot_nodes WHERE user_id IS NOT NULL"
        ),
        "by_kind": by_kind,
        "by_confidence": by_confidence,
        "by_source": by_source,
    }


SEED_NODES = [
    {
        "slug": "method-layered-read",
        "title": "Method: read a verse in layers",
        "kind": "method",
        "confidence": "working",
        "tags": ["method", "workflow"],
        "refs": ["Genesis 1:1"],
        "body": (
            "I read a verse in layers. First I read the plain words. Then I look at the Hebrew "
            "or Greek. Then I ask what the language, time period, and setting do. Then I compare "
            "old translations and witnesses. Then I look for cross-references. Only after that "
            "do I read commentary. I write down what is solid, what is a guess, and what is still "
            "a question."
        ),
    },
    {
        "slug": "how-sefirot-works",
        "title": "How this notebook works",
        "kind": "method",
        "confidence": "working",
        "tags": ["sefirot", "help", "method"],
        "refs": ["Genesis 1:1"],
        "body": (
            "Layer 1 is this notebook. Layer 2 is the set of personal cross-reference links "
            "that belong to a note. A link can point to a Bible verse or to another notebook "
            "note. Use recall to find what I already wrote, then trace to follow the links. "
            "This is a study memory, not a claim that my notes are authoritative."
        ),
    },
    {
        "slug": "logos-creation-and-incarnation",
        "title": "Logos: creation, wisdom, and incarnation",
        "kind": "theme",
        "confidence": "exploratory",
        "tags": ["logos", "creation", "intertextuality", "john"],
        "refs": ["Genesis 1:1", "John 1:1", "Proverbs 8:22"],
        "body": (
            "John 1:1 begins with the same Greek phrase as Genesis 1:1 in the Septuagint: "
            "en archē (\"in the beginning\"). That does not prove the two ideas are identical. "
            "It invites a comparison. Genesis begins with God creating by his word; John begins "
            "with the Word who is with God and is God. My working question: how does John use "
            "creation language to explain who Jesus is?"
        ),
    },
    {
        "slug": "genesis-order-from-chaos",
        "title": "Genesis: order from chaos",
        "kind": "insight",
        "confidence": "working",
        "tags": ["genesis", "creation", "chaos", "order"],
        "refs": ["Genesis 1:2", "Genesis 1:3"],
        "body": (
            "Genesis 1:2 describes the earth as unformed and empty, with darkness and deep water. "
            "Genesis 1:3 begins the ordering. I want to track the pattern: chaos, speech, "
            "separation, naming, order. I should read other ancient creation stories only after "
            "reading this one on its own terms."
        ),
    },
    {
        "slug": "daniel-switch-to-aramaic",
        "title": "Daniel switches to Aramaic",
        "kind": "language",
        "confidence": "working",
        "tags": ["daniel", "aramaic", "language-switch"],
        "refs": ["Daniel 2:4", "Daniel 7:28"],
        "body": (
            "Daniel 2:4 switches from Hebrew to Aramaic in the middle of the verse, when the "
            "Chaldeans answer the king. Aramaic runs through 7:28. This is a real language switch, "
            "not a guess. Why would the book do that? My working note: the court stories may be "
            "told in the empire's shared language, and the visions then return to Hebrew."
        ),
    },
    {
        "slug": "mark-talitha-aramaic",
        "title": "Mark keeps the Aramaic words at 5:41",
        "kind": "language",
        "confidence": "working",
        "tags": ["mark", "aramaic", "loanword", "gospel"],
        "refs": ["Mark 5:41", "Mark 5:42"],
        "body": (
            "Mark 5:41 keeps the Aramaic words \"talitha qum\" and then translates them: "
            "\"Little girl, I say to you, arise.\" The Greek text preserves the Aramaic phrase. "
            "This is direct evidence that an Aramaic-speaking setting is remembered. It is not "
            "proof that Jesus spoke only Aramaic."
        ),
    },
    {
        "slug": "shepherd-psalm-to-john",
        "title": "Shepherd language: Psalm 23 to John 10",
        "kind": "theme",
        "confidence": "exploratory",
        "tags": ["shepherd", "psalms", "john", "image"],
        "refs": ["Psalms 23:1", "John 10:11", "Ezekiel 34:11"],
        "body": (
            "Psalm 23 calls YHWH a shepherd. John 10 has Jesus call himself the good shepherd. "
            "The image is common in the ancient world, but the way each text uses it matters. "
            "I want to compare who leads, who feeds, who protects, and what danger is in view."
        ),
    },
    {
        "slug": "tyre-and-babylon-trade-lament",
        "title": "Tyre and Babylon: trade-lament language",
        "kind": "theme",
        "confidence": "exploratory",
        "tags": ["ezekiel", "revelation", "trade", "lament", "empire"],
        "refs": ["Ezekiel 27:1", "Revelation 18:1"],
        "body": (
            "Ezekiel 27 laments Tyre's trade empire and lists its goods and partners. Revelation 18 "
            "laments Babylon with similar trade language. I do not want to flatten this into "
            "\"all trade is bad.\" The question is what the text says about pride, violence, and "
            "the collapse of a system that people trusted."
        ),
    },
]

SEED_LINKS = [
    ("method-layered-read", "how-sefirot-works", None, "method",
     "The method note explains how I use this notebook.", 0.9),
    ("how-sefirot-works", "method-layered-read", None, "method",
     "The notebook is for the layered reading method.", 0.9),
    ("logos-creation-and-incarnation", "genesis-order-from-chaos", None, "echo",
     "Both notes track creation language; compare the opening frames.", 0.8),
    ("genesis-order-from-chaos", "logos-creation-and-incarnation", None, "theme",
     "The creation pattern is one background for John's Logos.", 0.8),
    ("logos-creation-and-incarnation", None, "Genesis 1:1", "echo",
     "The Greek opening phrase is the same in the Septuagint.", 0.9),
    ("logos-creation-and-incarnation", None, "John 1:1", "anchor",
     "This is the main verse for the note.", 1.0),
    ("genesis-order-from-chaos", None, "Genesis 1:2", "anchor",
     "The unformed/empty state before the ordering word.", 1.0),
    ("daniel-switch-to-aramaic", "mark-talitha-aramaic", None, "language-evidence",
     "Both notes are evidence for Aramaic in the biblical text, in different ways.", 0.7),
    ("daniel-switch-to-aramaic", None, "Daniel 2:4", "language-evidence",
     "The Hebrew-to-Aramaic switch happens inside this verse.", 1.0),
    ("mark-talitha-aramaic", None, "Mark 5:41", "anchor",
     "The retained Aramaic phrase is the reason for the note.", 1.0),
    ("shepherd-psalm-to-john", None, "Psalms 23:1", "anchor",
     "The classic shepherd image for YHWH.", 1.0),
    ("shepherd-psalm-to-john", None, "John 10:11", "fulfills",
     "Jesus applies shepherd language to himself.", 0.9),
    ("shepherd-psalm-to-john", "logos-creation-and-incarnation", None, "theme",
     "Both are image-and-identity notes about Jesus.", 0.6),
    ("tyre-and-babylon-trade-lament", None, "Ezekiel 27:1", "anchor",
     "The lament over Tyre begins here.", 1.0),
    ("tyre-and-babylon-trade-lament", None, "Revelation 18:1", "echo",
     "Babylon's trade lament echoes the Tyre material.", 0.8),
    ("tyre-and-babylon-trade-lament", "shepherd-psalm-to-john", None, "contrast",
     "One note is about empire and trade; the other about shepherd leadership.", 0.4),
]


def seed_defaults(conn=None) -> dict:
    """Insert the starter notebook if it is missing.

    Existing user edits are never overwritten.  Links are updated in place so
    the seed notes stay connected across incremental builds.
    """
    c = _c(conn)
    ids: dict[str, int] = {}
    for spec in SEED_NODES:
        row = c.execute("SELECT id FROM sefirot_nodes WHERE slug=?", (spec["slug"],)).fetchone()
        if row:
            ids[spec["slug"]] = row["id"]
            continue
        refs = canon_refs(spec.get("refs") or [])
        tags = _normalize_tags(spec.get("tags") or [])
        cur = c.execute(
            "INSERT INTO sefirot_nodes(slug,title,body,kind,refs,tags,parent_id,confidence,source,meta) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (spec["slug"], spec["title"], spec.get("body", ""), spec.get("kind", "insight"),
             _dump(refs), _dump(tags), None, spec.get("confidence", "exploratory"),
             "seed", _dump({"seed": True, "note": "Starter example; edit or archive it freely."})),
        )
        ids[spec["slug"]] = cur.lastrowid
    for from_slug, to_slug, to_ref, relation, note, weight in SEED_LINKS:
        frm = ids.get(from_slug)
        if not frm:
            continue
        if to_slug:
            to_node = ids.get(to_slug)
            if not to_node:
                continue
            row = c.execute(
                "SELECT id FROM sefirot_links WHERE from_node=? AND to_node=? AND relation=?",
                (frm, to_node, relation),
            ).fetchone()
            if row:
                c.execute("UPDATE sefirot_links SET note=?, weight=? WHERE id=?",
                          (note, weight, row["id"]))
            else:
                c.execute(
                    "INSERT INTO sefirot_links(from_node,to_node,to_ref,relation,note,weight,source) "
                    "VALUES(?,?,?,?,?,?,?)", (frm, to_node, None, relation, note, weight, "seed"),
                )
        else:
            refs = canon_refs([to_ref])
            if len(refs) != 1:
                continue
            row = c.execute(
                "SELECT id FROM sefirot_links WHERE from_node=? AND to_ref=? AND relation=?",
                (frm, refs[0], relation),
            ).fetchone()
            if row:
                c.execute("UPDATE sefirot_links SET note=?, weight=? WHERE id=?",
                          (note, weight, row["id"]))
            else:
                c.execute(
                    "INSERT INTO sefirot_links(from_node,to_node,to_ref,relation,note,weight,source) "
                    "VALUES(?,?,?,?,?,?,?)", (frm, None, refs[0], relation, note, weight, "seed"),
                )
    c.commit()
    reindex(c)
    return stats(c)
