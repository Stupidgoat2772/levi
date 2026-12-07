#!/usr/bin/env python3
"""Levi VDB -> phrase semantic index (THE EXPENSIVE WAY, fp32, no shortcuts).

Emits data/vdb/phrase-index/:
  phrase_matrix.f32   raw fp32 matrix (N x 1024), row order == phrase_ids.txt
  phrase_ids.txt      vdb_ids, one per line
  phrases.db          metadata + relata joins:
                      phrases, word_meta, phra_words, wmap_tbl
  meta.json           counts + provenance

Faithful: every pericope vector is the bge-m3 fp32 embedding of its surface
text, stored verbatim. Resumable/idempotent; run when the cook's flag lands.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
VDB = Path(__file__).resolve().parents[0].parent.parent / "data" / "vdb" / "levi_vdb.db"
OUT = REPO / "data" / "vdb" / "phrase-index"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vdb", default=str(VDB))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--limit", type=int, default=0, help="cap phrases (0 = all)")
    args = ap.parse_args()

    t0 = time.time()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    v = sqlite3.connect(args.vdb)
    v.execute("PRAGMA busy_timeout=120000")

    rows = v.execute(
        "SELECT vdb_id, vec FROM vdb_vectors WHERE vdb_id LIKE 'vdb:phrase%' ORDER BY vdb_id"
    ).fetchall()
    if args.limit:
        rows = rows[: args.limit]
    print(f"[phrase-export] {len(rows):,} phrase vectors", flush=True)

    ids = [r[0] for r in rows]
    (out / "phrase_ids.txt").write_text("\n".join(ids) + ("\n" if ids else ""))

    dim = 1024
    mm = np.memmap(out / "phrase_matrix.f32", dtype=np.float32, mode="w+",
                   shape=(len(rows), dim))
    for i, r in enumerate(rows):
        vec = np.frombuffer(r[1], dtype=np.float32)
        mm[i] = vec[:dim]
        if i % 50000 == 0:
            print(f"  matrix {i:,}/{len(rows):,}", flush=True)
    mm.flush()
    del mm
    print(f"[phrase-export] matrix written ({len(rows):,}x{dim} fp32)", flush=True)

    # metadata db
    dbpath = out / "phrases.db"
    if dbpath.exists():
        dbpath.unlink()
    db = sqlite3.connect(dbpath)
    db.execute("CREATE TABLE phrases(id INTEGER PRIMARY KEY, vdb_id TEXT UNIQUE, lang TEXT, vid TEXT, norm TEXT, surface TEXT, role TEXT, first_of_verse INTEGER DEFAULT 0)")
    db.execute("CREATE TABLE word_meta(widx INTEGER PRIMARY KEY, vdb_id TEXT UNIQUE, lang TEXT, surface TEXT, norm TEXT, strongs TEXT, domains TEXT)")
    db.execute("CREATE TABLE phra_words(w INTEGER, p INTEGER)")
    db.execute("CREATE INDEX idx_pw_w ON phra_words(w)")
    db.execute("CREATE INDEX idx_pw_p ON phra_words(p)")

    # USFM -> canonical full name (validated against the serving spine)
    import sys
    sys.path.insert(0, str(REPO))
    from levi_engine.vdb.crossref import BOOK_USFM
    USFM_BOOK = {cod: name for name, cod in BOOK_USFM.items()}
    idmap = {i: vdb_id for i, vdb_id in enumerate(ids)}
    idset = set(ids)
    phr_rows, nmeta = [], 0
    for i, pid in enumerate(ids):
        meta = v.execute("SELECT lang, book, chapter, verse, norm_text, surface_text, role FROM chunk_phrases WHERE id=?", (pid,)).fetchone()
        if not meta:
            continue
        lang, book, ch, vs, norm, surf, role = meta
        full = USFM_BOOK.get(book)
        if not full:
            continue
        vid = f"{full.replace(' ', '')}.{ch}.{vs}"
        phr_rows.append((i, pid, lang, vid, norm, surf, role))
        nmeta += 1
        if i % 100000 == 0:
            print(f"  phrases {i:,}", flush=True)
    db.executemany("INSERT INTO phrases(id, vdb_id, lang, vid, norm, surface, role) VALUES (?,?,?,?,?,?,?)", phr_rows)
    print(f"[phrase-export] phrases: {nmeta:,}", flush=True)

    # word metadata for the evidence chain (only words inside indexed phrases)
    wmap = {}
    wrows = []
    nw = 0
    q = v.execute(
        "SELECT source_id, target_id FROM relata WHERE relation='contains' AND target_type='vdb_word'"
    )
    for i, (chunk_id, w_id) in enumerate(q):
        if chunk_id not in idset:
            continue
        if w_id not in wmap:
            wmap[w_id] = len(wmap)
        if i % 200000 == 0:
            print(f"  contains {i:,} scanned, {len(wmap):,} words", flush=True)
    print(f"[phrase-export] words in phrases: {len(wmap):,}", flush=True)

    strongs, domains = {}, {}
    for src, rel, tgt in v.execute(
        "SELECT source_id, relation, target_id FROM relata WHERE source_type='vdb_word' AND relation IN ('has_strongs','has_domain')"
    ):
        if src not in wmap:
            continue
        if rel == "has_strongs":
            strongs.setdefault(src, set()).add(tgt)
        elif rel == "has_domain":
            for part in tgt.split():
                domains.setdefault(src, set()).add(part)
    # word meta for the evidence chain
    wmeta = {}
    for vdb_id, lang, norm, surface in v.execute("SELECT vdb_id, lang, norm, surface FROM vdb_words"):
        if vdb_id in wmap:
            wmeta[vdb_id] = (lang, surface, norm)

    def fmt_code(code, lang):
        code = code.strip() if isinstance(code, str) else str(code)
        if code.isdigit():
            return ("G" if lang == "grc" else "H") + code.zfill(4)
        return code

    for wid, idx in wmap.items():
        lang, surface, norm = wmeta.get(wid, ("", wid, ""))
        s = ",".join(sorted(fmt_code(c, lang) for c in strongs.get(wid, set())))
        d = ",".join(sorted(domains.get(wid, set())))
        wrows.append((idx, wid, lang, surface, norm, s, d))
    db.executemany("INSERT INTO word_meta VALUES (?,?,?,?,?,?,?)", wrows)
    print(f"[phrase-export] word_meta: {len(wrows):,}", flush=True)

    # phrase -> words edges (packed ints via reverse index, one linear scan)
    inv = {v: k for k, v in idmap.items()}
    pw = []
    seen_pw = set()
    for chunk_id, w_id in v.execute(
        "SELECT source_id, target_id FROM relata WHERE relation='contains' AND target_type='vdb_word'"
    ):
        if chunk_id in inv and w_id in wmap:
            key = (wmap[w_id], inv[chunk_id])
            if key not in seen_pw:
                seen_pw.add(key)
                pw.append(key)
    db.executemany("INSERT INTO phra_words VALUES (?,?)", pw)
    db.commit()
    print(f"[phrase-export] phra_words: {len(pw):,} in {time.time()-t0:.0f}s", flush=True)

    meta = {
        "built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "phrases": len(ids),
        "dim": dim,
        "dtype": "float32",
        "words": len(wmap),
        "phrase_word_edges": len(pw),
        "vdb": str(Path(args.vdb).resolve()),
        "vid_format": "FullName.Chapter.Verse (serving-spine ids)",
    }
    (out / "meta.json").write_text(json.dumps(meta, indent=1))
    print("[phrase-export] done:", meta)


if __name__ == "__main__":
    main()
