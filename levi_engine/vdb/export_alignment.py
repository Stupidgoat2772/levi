#!/usr/bin/env python3
"""Levi VDB -> word-level Hebrew<->Greek lexical alignment (serving payload).

Reads the relata `lxx_equivalent` edges (word-level alignment hints,
sourced from the MACULA corpus; linguistic hints only -- by operator
decree the LXX never becomes a text channel). Emits:

  lex_align.db           grc_strong <-> heb_strong pairs + surfaces/norms
                         + occurrence count (n)

Codes use the serving-spine format (G####/H####) so the API can join
words.strongs_base directly. No glosses here: the serving lexicon
carries those authoritatively.
"""
from __future__ import annotations

import argparse
import sqlite3
import time
from pathlib import Path

VDB = Path(__file__).resolve().parents[2] / "data" / "vdb" / "levi_vdb.db"
OUT = Path(__file__).resolve().parents[2] / "data" / "vdb" / "lex_align.db"


def fmt_code(code: str, lang: str) -> str:
    code = code.strip() if isinstance(code, str) else str(code)
    if code.isdigit():
        return ("G" if lang == "grc" else "H") + code.zfill(4)
    return code


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vdb", default=str(VDB))
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    t0 = time.time()
    v = sqlite3.connect(args.vdb)
    v.execute("PRAGMA busy_timeout=120000")

    # 1. collect the aligned word ids (both directions of the edge set)
    edges = v.execute(
        "SELECT source_id, target_id FROM relata "
        "WHERE relation='lxx_equivalent' AND target_type='vdb_word'"
    ).fetchall()
    needed = set()
    heb_ids, grc_ids = set(), set()
    for s_id, t_id in edges:
        needed.add(s_id)
        needed.add(t_id)
        heb_ids.add(s_id)
        grc_ids.add(t_id)
    print(f"[align] edges: {len(edges):,} | hebrew words {len(heb_ids):,} "
          f"| greek words {len(grc_ids):,}", flush=True)

    # 2. word text + lang for every aligned word
    wmeta = {}
    for wid, lang, norm, surface in v.execute(
        "SELECT vdb_id, lang, norm, surface FROM vdb_words"
    ):
        if wid in needed:
            wmeta[wid] = (lang, surface or "", norm or "")
    print(f"[align] word meta resolved: {len(wmeta):,}", flush=True)

    # 3. strongs codes for those words (single pass over has_strongs)
    strongs = {}
    for wid, code in v.execute(
        "SELECT source_id, target_id FROM relata WHERE relation='has_strongs'"
    ):
        if wid in needed:
            strongs.setdefault(wid, set()).add(code)
    print(f"[align] strongs mapped for {len(strongs):,} words", flush=True)

    # 4. build strong-keyed pairs (aggregate; keep best surface)
    pairs = {}
    no_s_heb = no_s_grc = 0
    for s_id, t_id in edges:
        sm = wmeta.get(s_id)
        tm = wmeta.get(t_id)
        if not sm or not tm:
            continue
        hs = strongs.get(s_id)
        gs = strongs.get(t_id)
        if not hs:
            no_s_heb += 1
            continue
        if not gs:
            no_s_grc += 1
            continue
        for h in sorted(hs):
            for g in sorted(gs):
                key = (fmt_code(g, "grc"), fmt_code(h, "heb"))
                cur = pairs.get(key)
                if cur is None:
                    pairs[key] = [1, tm[1], tm[2], sm[1], sm[2]]
                else:
                    cur[0] += 1
    print(f"[align] pairs: {len(pairs):,} (skipped: heb-no-strongs {no_s_heb:,}, "
          f"grc-no-strongs {no_s_grc:,})", flush=True)

    out = Path(args.out)
    if out.exists():
        out.unlink()
    db = sqlite3.connect(out)
    db.execute("CREATE TABLE lex_align("
               "grc_strong TEXT, heb_strong TEXT, "
               "grc_surface TEXT, grc_norm TEXT, "
               "heb_surface TEXT, heb_norm TEXT, n INTEGER)")
    db.executemany(
        "INSERT INTO lex_align VALUES (?,?,?,?,?,?,?)",
        [(g, h, row[1], row[2], row[3], row[4], row[0])
         for (g, h), row in pairs.items()],
    )
    db.execute("CREATE INDEX idx_la_grc ON lex_align(grc_strong)")
    db.execute("CREATE INDEX idx_la_heb ON lex_align(heb_strong)")
    db.commit()
    print(f"[align] wrote {out} in {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
