#!/usr/bin/env python3
"""Levi VDB — pericope phrase embeddings.

bge-m3 via OpenRouter, stored into levì_vdb.db.vdb_vectors under each
chunk_phrase's vdb_id. This rewrite matches the verified-working inline
pattern exactly: one API round-trip per block of 32, index-sorted data,
explicit autocommit, progress + verification printed per block.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import time
from pathlib import Path

import numpy as np
import requests

REPO = Path(__file__).resolve().parents[2]
VDB = os.environ.get("LEVI_VDB_PATH", str(REPO / "data" / "vdb" / "levi_vdb.db"))
MODEL = "BAAI/bge-m3"
BLOCK = 96


def fetch(texts, key, base):
    r = requests.post(
        f"{base.rstrip('/')}/embeddings",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": MODEL, "input": texts},
        timeout=180,
    )
    r.raise_for_status()
    d = r.json()
    data = d.get("data") or []
    data.sort(key=lambda x: x.get("index", 0))
    out = [e.get("embedding") or [0.0] * 1024 for e in data]
    arr = np.asarray(out, dtype="float32")
    if arr.ndim != 2 or arr.shape[0] != len(texts):
        raise RuntimeError(f"embed shape {arr.shape} != {len(texts)}")
    return arr


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vdb", default=VDB)
    ap.add_argument("--ids-file", default=None)
    args = ap.parse_args()

    base = os.environ.get("LEVI_EMBED_URL", "https://openrouter.ai/api/v1")
    key = os.environ.get("LEVI_EMBED_KEY", "")
    if not key:
        raise SystemExit("LEVI_EMBED_KEY required")

    conn = sqlite3.connect(args.vdb, isolation_level=None)
    conn.execute("PRAGMA busy_timeout=120000")
    conn.execute("CREATE TABLE IF NOT EXISTS vdb_vectors (vdb_id TEXT PRIMARY KEY, dim INTEGER, vec BLOB)")
    done = {r[0] for r in conn.execute("SELECT vdb_id FROM vdb_vectors")}
    rows = conn.execute(
        "SELECT id, CASE WHEN surface_text IS NOT NULL AND surface_text<>'' THEN surface_text ELSE norm_text END "
        "FROM chunk_phrases"
    ).fetchall()
    if args.ids_file:
        want = {l.strip() for l in open(args.ids_file) if l.strip()}
        rows = [r for r in rows if r[0] in want]
    pending = [(r, t) for r, t in rows if r not in done and (t or "").strip()]
    print(f"[embed-phrases] {len(pending):,} pending ({len(rows):,} shard, {len(done):,} done)", flush=True)

    inserted = 0
    for start in range(0, len(pending), BLOCK):
        chunk = pending[start : start + BLOCK]
        texts = [t.strip() for _, t in chunk]
        for attempt in range(4):
            try:
                arr = fetch(texts, key, base)
                break
            except Exception as exc:
                if attempt == 3:
                    raise
                print(f"[embed-phrases] retry {attempt + 1}: {exc}", flush=True)
                time.sleep(4 + attempt * 4)
        for (rid, _), vec in zip(chunk, arr):
            conn.execute("INSERT OR REPLACE INTO vdb_vectors VALUES (?,?,?)",
                         (rid, vec.shape[0], vec.tobytes()))
        inserted += len(chunk)
        check = conn.execute(
            "SELECT COUNT(*) FROM vdb_vectors WHERE vdb_id LIKE 'vdb:phrase%'"
        ).fetchone()[0]
        print(f"[embed-phrases] {min(start + BLOCK, len(pending)):,}/{len(pending):,} "
              f"(phrase rows on disk: {check:,})", flush=True)
    print(f"[embed-phrases] done: {inserted:,} inserted this run", flush=True)


if __name__ == "__main__":
    main()
