#!/usr/bin/env python3
"""graph3d.py — encode the Levi verse graph as a 3D layout for the brain visualizer.

The "brain" is the scripture graph: 31,102 verses, 1,189 chapters, and 256,649
cross-reference edges. Rendering 31k nodes and 182k verse-level edges in a
browser background is doable, but the *structure* of the Bible lives at the
chapter level. So the encoding is two-tier:

1. Chapter lattice — every chapter is a node. Two chapters share an edge for
   every cross-reference between their verses; the weight is the sum of
   (positive) OpenBible votes. Layout: a normalized-graph-Laplacian spectral
   embedding into R^3 (the three smallest non-trivial eigenvectors), then ~120
   rounds of vectorized force relaxation (edge springs, node repulsion) so the
   spectral skeleton decompresses into an organic constellation. The result is
   deterministic up to eigenvector sign/rotation, which we canonicalize:
   center at origin, PCA-align the principal axis to Y (the "spine"), and
   scale to the unit sphere.

2. Verse rings — verses are placed procedurally (no per-verse coordinates
   shipped): the k-th verse of a chapter with n verses sits at an angle
   golden_angle * k around the chapter centroid on a small circle whose radius
   grows with chapter degree ("hub" chapters are bigger); a deterministic
   vertical jitter spreads the disc. The client reproduces this exactly, so
   the payload stays small (chapter positions + edges only).

Output JSON: { meta, chapters: [{id, book, chapter, n, x, y, z, hub}],
edges: [[i, j, w], ...] } with edges thresholded to a size a phone can draw.

Run (host, dev-time only; numpy/scipy needed):
    LEVI_DB_PATH=/root/levi-deploy/levi.db python3 levi_engine/vdb/graph3d.py -o /tmp/graph3d.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import laplacian
from scipy.sparse.linalg import eigsh

GOLDEN = math.pi * (3.0 - math.sqrt(5.0))

BOOKS_OT = [
    "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy", "Joshua",
    "Judges", "Ruth", "1Samuel", "2Samuel", "1Kings", "2Kings",
    "1Chronicles", "2Chronicles", "Ezra", "Nehemiah", "Esther", "Job",
    "Psalms", "Proverbs", "Ecclesiastes", "SongofSolomon", "Isaiah",
    "Jeremiah", "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel",
    "Amos", "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk", "Zephaniah",
    "Haggai", "Zechariah", "Malachi",
]
OT = set(BOOKS_OT)


def load_graph(db_path: str):
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    cur = con.cursor()

    # Chapter index
    cur.execute("SELECT DISTINCT book, chapter FROM verses ORDER BY book, chapter")
    rows = cur.fetchall()
    key = {f"{b}.{c}": i for i, (b, c) in enumerate(rows)}
    books = [b for b, _ in rows]
    chapters = [c for _, c in rows]
    n_ch = len(rows)

    # Verse counts per chapter (drives ring radius + point count)
    counts = np.zeros(n_ch, dtype=np.int64)
    for idx, (b, c) in enumerate(rows):
        counts[idx] = cur.execute(
            "SELECT COUNT(*) FROM verses WHERE book=? AND chapter=?", (b, c)
        ).fetchone()[0]

    # Aggregate cross-refs to chapter pairs; positive votes only, no self-loops.
    cur.execute("SELECT from_id, to_id, votes FROM cross_refs WHERE votes > 0")
    I, J, W = [], [], []
    seen_ve = {}  # (a, b) -> max votes; dedupes the same pair across sources
    for from_id, to_id, votes in cur.fetchall():
        b1, c1, v1 = from_id.rsplit(".", 2)
        b2, c2, v2 = to_id.rsplit(".", 2)
        i = key.get(f"{b1}.{c1}")
        j = key.get(f"{b2}.{c2}")
        if i is None or j is None or i == j:
            continue
        I.append(i)
        J.append(j)
        W.append(votes)
        if from_id != to_id:
            a = i * 256 + (int(v1) - 1)
            b = j * 256 + (int(v2) - 1)
            seen_ve[(a, b)] = max(seen_ve.get((a, b), 0), votes)
    con.close()

    # Symmetric aggregated weight matrix (directed rows appear once per pair).
    A = coo_matrix((W, (I, J)), shape=(n_ch, n_ch)).tocsr()
    A = A + A.T
    A.setdiag(0)
    A = A.tocoo()
    ve = [[a, b, v] for (a, b), v in seen_ve.items()]
    return A, books, chapters, counts, n_ch, ve


def spectral_embed(A, dims=3, seed=0):
    """Normalized Laplacian embedding: eigenvectors 2..dims+1 (smallest nonzero)."""
    L = laplacian(A, normed=True)
    np.random.seed(seed)
    vals, vecs = eigsh(L, k=dims + 2, which="SM", maxiter=1000)
    idx = np.argsort(np.abs(vals))
    vecs = vecs[:, idx]
    vals = vals[idx]
    # Skip near-zero eigenvector(s); take the next `dims`.
    cut = 0
    while cut < len(vals) and abs(vals[cut]) < 1e-8:
        cut += 1
    E = vecs[:, cut : cut + dims].astype(np.float64)
    # Degenerate safeguard: if fewer than dims nonzero vectors, pad.
    if E.shape[1] < dims:
        rng = np.random.default_rng(seed)
        pad = rng.normal(0, 1e-3, size=(E.shape[0], dims - E.shape[1]))
        E = np.hstack([E, pad])
    return E


def relax(A, pos, iters=120, seed=0):
    """Vectorized 3D force relaxation: springs along edges, repulsion on a
    kNN-ish neighborhood (we cap pairwise repulsion with a soft cutoff so the
    O(n^2) pass stays cheap at 1,189 nodes)."""
    n = pos.shape[0]
    rng = np.random.default_rng(seed)
    A = A.tocoo()
    rows, cols, data = A.row, A.col, A.data.astype(np.float64)
    wmax = float(data.max()) if data.size else 1.0
    w = np.log1p(data / max(wmax, 1e-9))          # log-weight springs
    w = np.clip(w / (w.max() + 1e-9), 0.05, 1.0)  # normalized edge pull
    # Average degree for spring length tuning
    deg = np.bincount(rows, minlength=n).astype(np.float64) + 1e-3
    k_spring = 0.045
    target = 1.9 / math.sqrt(n)                    # ~0.055 at n=1189
    k_rep = 3.2 / n
    for t in range(iters):
        # Springs
        d = pos[rows] - pos[cols]
        dist = np.linalg.norm(d, axis=1)
        dist = np.maximum(dist, 1e-4)
        f = (k_spring * w * (dist - target))[:, None] * (d / dist[:, None])
        F = np.zeros_like(pos)
        np.add.at(F, rows, -f)
        np.add.at(F, cols, f)
        # Repulsion (soft cutoff)
        D = pos[:, None, :] - pos[None, :, :]
        dist2 = np.einsum("ijk,ijk->ij", D, D)
        np.fill_diagonal(dist2, 1.0)
        dist = np.sqrt(dist2)
        cutoff = 0.16
        mask = dist < cutoff
        inv = np.where(mask, 1.0 / np.maximum(dist, 1e-3), 0.0)
        R = (D * (k_rep * inv * inv * (1.0 - dist / cutoff))[:, :, None])
        F += R.sum(axis=1)
        # Global centering + damping
        F -= F.mean(axis=0)
        step = np.clip(np.linalg.norm(F, axis=1), 0, 0.04)[:, None]
        Fn = np.linalg.norm(F, axis=1, keepdims=True)
        Fn = np.maximum(Fn, 1e-6)
        pos = pos + F / Fn * step
        if t % 20 == 0 and t > 0:
            pos = pos * (0.55 / max(np.linalg.norm(pos, axis=1).max(), 1e-6))
    return pos


def canonicalize(pos, seed=0):
    """Center, PCA-align the principal axis to Y (the spine), scale to unit ball."""
    pos = pos - pos.mean(axis=0)
    u, s, vt = np.linalg.svd(pos, full_matrices=False)
    # Rotate so the largest component points along +Y
    rot = vt.T if not np.isclose(s, 0).all() else np.eye(pos.shape[1])
    # Build rotation aligning first principal axis to Y
    p = rot[:, 0]
    y = np.array([0.0, 1.0, 0.0])
    axis = np.cross(p, y)
    an = np.linalg.norm(axis)
    if an > 1e-8:
        axis /= an
        ang = math.acos(float(np.clip(np.dot(p, y), -1.0, 1.0)))
        K = np.array([
            [0, -axis[2], axis[1]],
            [axis[2], 0, -axis[0]],
            [-axis[1], axis[0], 0],
        ])
        R = np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * (K @ K)
    else:
        R = np.eye(3)
    pos = pos @ R.T
    # Deterministic sign flips (max-abs coordinate per axis positive-heavy)
    for ax in range(3):
        side = pos[:, ax]
        if np.abs(side.min()) > side.max():
            pos[:, ax] = -pos[:, ax]
    r = np.linalg.norm(pos, axis=1).max()
    return pos * (1.0 / max(r, 1e-6))


def hubness(A, n):
    d = np.asarray(A.sum(axis=1)).ravel().astype(np.float64)
    d = np.log1p(d)
    dmax = d.max() if d.size else 1.0
    return d / max(dmax, 1e-9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.environ.get("LEVI_DB_PATH", "levi.db"))
    ap.add_argument("-o", "--out", default="graph3d.json")
    ap.add_argument("--edges", type=int, default=12000,
                    help="max edges kept in the export (top by weight)")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    A, books, chapters, counts, n, ve = load_graph(args.db)
    print(f"chapters={n} edges(pairs)={A.nnz // 2} verse_edges={len(ve)}")

    E = spectral_embed(A, dims=3, seed=args.seed)
    pos = relax(A, E.copy(), iters=140, seed=args.seed)
    pos = canonicalize(pos)

    hub = hubness(A, n)

    # Edge export: top-N by weight (symmetrized A holds weights per direction;
    # take upper triangle).
    Au = A.tocoo()
    mask = Au.row < Au.col
    rows, cols, ws = Au.row[mask], Au.col[mask], Au.data[mask]
    order = np.argsort(ws)[::-1]
    keep = order[: args.edges]
    edges = [[int(rows[k]), int(cols[k]), float(ws[k])] for k in keep]
    wmax = max((w for _, _, w in edges), default=1.0)
    edges = [[i, j, round(w / wmax, 4)] for i, j, w in edges]

    chapters_out = [
        {
            "id": f"{books[i]}.{chapters[i]}",
            "book": books[i],
            "chapter": int(chapters[i]),
            "n": int(counts[i]),
            "x": round(float(pos[i, 0]), 6),
            "y": round(float(pos[i, 1]), 6),
            "z": round(float(pos[i, 2]), 6),
            "hub": round(float(hub[i]), 4),
            "testament": "OT" if books[i] in OT else "NT",
        }
        for i in range(n)
    ]

    import datetime
    out = {
        "meta": {
            "method": "chapter-graph: normalized-Laplacian spectral embed (3D) + "
                      "force relaxation; verses = golden-angle rings around "
                      "chapter centroids (client-side); verse edges packed as "
                      "[ch*256+verse-1, ch*256+verse-1, votes]",
            "built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "source_db": str(Path(args.db).resolve().name),
            "verses": int(counts.sum()),
            "chapters": n,
            "edges": len(edges),
            "verse_edges": len(ve),
            "seed": args.seed,
        },
        "chapters": chapters_out,
        "edges": edges,
        "ve": ve,
    }
    Path(args.out).write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote {args.out}: {len(chapters_out)} chapters, {len(edges)} edges, "
          f"{int(counts.sum())} verses")


if __name__ == "__main__":
    main()
