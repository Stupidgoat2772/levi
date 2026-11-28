#!/usr/bin/env python3
"""Levi VDB — pericope phrase embeddings (the main Levi feature).

bge-m3, 1024-d, no instruction prefix, fp32. Embeds every chunk_phrase's
surface_text (true original pericope) into vdb_vectors under the phrase's
vdb_id — the semantic search surfaces the pericope itself, with its relata
graph attached, not a derived word aggregate.

Dual backend:
  --backend openrouter  (default): parallel HTTP batches, cheap + fast
  --backend local       : SentenceTransformer on CPU (slow; fallback)
Shard-friendly (--ids-file), resumable (skips vdb_ids already stored),
WAL + busy timeout for concurrent workers on the same VDB file.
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


def embed_openrouter(texts: list[str], key: str, base: str, batch: int = 64) -> np.ndarray:
    out = []
    for i in range(0, len(texts), batch):
        chunk = texts[i:i + batch]
        for attempt in range(5):
            try:
                r = requests.post(
                    f"{base}/embeddings",
                    headers={"Authorization": f"Bearer {key}"},
                    json={"model": MODEL, "input": chunk},
                    timeout=180,
                )
                r.raise_for_status()
                data = r.json()["data"]
                data.sort(key=lambda d: d["index"])
                out.extend(d["embedding"] for d in data)
                break
            except Exception as exc:
                if attempt == 4:
                    raise
                time.sleep(3 + attempt * 5)
                print(f"[embed] retry {attempt + 1}: {exc}", flush=True)
    arr = np.asarray(out, dtype="float32")
    if arr.size:
        arr /= np.linalg.norm(arr, axis=1, keepdims=True)
    return arr


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vdb", default=VDB)
    ap.add_argument("--ids-file", default=None)
    ap.add_argument("--backend", default="openrouter", choices=["openrouter", "local"])
    ap.add_argument("--batch", type=int, default=64)
    args = ap.parse_args()

    env = {}
    if args.backend == "openrouter":
        env["base"] = os.environ.get("LEVI_EMBED_URL", "https://openrouter.ai/api/v1").rstrip("/")
        env["key"] = os.environ.get("LEVI_EMBED_KEY", "")
        if not env["key"]:
            raise SystemExit("LEVI_EMBED_KEY required for openrouter backend")
    else:
        from sentence_transformers import SentenceTransformer
        env["model"] = SentenceTransformer(MODEL)

    conn = sqlite3.connect(args.vdb)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=120000")
    conn.execute("CREATE TABLE IF NOT EXISTS vdb_vectors (vdb_id TEXT PRIMARY KEY, dim INTEGER, vec BLOB)")
    conn.commit()

    done = {r[0] for r in conn.execute("SELECT vdb_id FROM vdb_vectors")}
    rows = conn.execute(
        "SELECT id, CASE WHEN surface_text IS NOT NULL AND surface_text<>'' THEN surface_text ELSE norm_text END FROM chunk_phrases"
    ).fetchall()
    if args.ids_file:
        want = {l.strip() for l in open(args.ids_file) if l.strip()}
        rows = [r for r in rows if r[0] in want]
    pending = [(r, t) for r, t in rows if r not in done and (t or "").strip()]
    print(f"[embed-phrases] {len(pending):,} pending ({len(rows):,} shard, {len(done):,} done)", flush=True)

    for start in range(0, len(pending), 512):
        chunk = pending[start:start + 512]
        texts = [t.strip() for _, t in chunk]
        if args.backend == "openrouter":
            vecs = embed_openrouter(texts, env["key"], env["base"], batch=args.batch)
        else:
            vecs = env["model"].encode(texts, normalize_embeddings=True, batch_size=args.batch,
                                       convert_to_numpy=True, show_progress_bar=False)
            vecs = vecs.astype("float32")
        with conn:
            for (row, _), vec in zip(chunk, vecs):
                conn.execute("INSERT OR REPLACE INTO vdb_vectors VALUES (?,?,?)",
                             (row[0], vecs.shape[1], vec.tobytes()))
        print(f"[embed-phrases] {min(start + 512, len(pending)):,}/{len(pending):,}", flush=True)
    n = conn.execute("SELECT COUNT(*) FROM vdb_vectors").fetchone()[0]
    print(f"[embed-phrases] done: {n:,} vectors total in VDB", flush=True)


if __name__ == "__main__":
    main()
