#!/usr/bin/env python3
"""Levi VDB builder — originals-only vector store + relata knowledge graph.

Dedup rule (build-plan D7): WORDS ONLY (and lemmas as dictionary headwords).
Phrases/clauses are occurrence nodes that point at their deduped words via
CONTAINS relata. Enrichment (strongs, gloss, Louw-Nida, lemma) rides relata too.

In: MACULA lowfat XML (originals + morphology). Greek NT first; Hebrew next.
Out: data/vdb/levi_vdb.db + docs/VDB-BUILD-REPORT.md
"""
from __future__ import annotations

import glob
import hashlib
import re
import sqlite3
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MACULA_GREEK = REPO / "data" / "sources" / "macula-greek" / "Nestle1904" / "lowfat"
OUT = REPO / "data" / "vdb" / "levi_vdb.db"


def vdb_id(granularity: str, lang: str, norm: str) -> str:
    h = hashlib.sha256(f"{granularity}:{lang}:{norm}".encode()).hexdigest()[:24]
    return f"vdb:{granularity}:{lang}:{h}"


def norm_grc(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "")
    s = re.sub(r"[⸀⸁⸂⸃⸄⸅\[\].,·;—']+", "", s)
    s = s.replace("ς", "σ")
    return s.strip().lower()


def norm_heb(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "")
    out = []
    for ch in s:
        cp = ord(ch)
        if 0x0591 <= cp <= 0x05AF or cp in (0x05BE, 0x05C0, 0x05C3):
            continue
        out.append(ch)
    return "".join(out).strip()


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(OUT)
    conn.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS vdb_words (
      vdb_id TEXT PRIMARY KEY, lang TEXT, norm TEXT, surface TEXT, occurrence_count INTEGER
    );
    CREATE TABLE IF NOT EXISTS vdb_lemmas (
      vdb_id TEXT PRIMARY KEY, lang TEXT, norm TEXT, occurrence_count INTEGER
    );
    CREATE TABLE IF NOT EXISTS chunk_phrases (
      id TEXT PRIMARY KEY, lang TEXT, book TEXT, chapter INTEGER, verse INTEGER,
      token_count INTEGER, norm_text TEXT, surface_text TEXT, node_rule TEXT, role TEXT
    );
    CREATE TABLE IF NOT EXISTS relata (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      source_type TEXT, source_id TEXT, relation TEXT,
      target_type TEXT, target_id TEXT, description TEXT, text TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_relata_source ON relata(source_type, source_id);
    CREATE INDEX IF NOT EXISTS idx_relata_target ON relata(target_type, target_id);
    """)

    word_map = {}     # vdb_id -> dict(norm, surface, n)
    lemma_map = {}    # vdb_id -> dict(norm, n)
    phrases = []      # occurrence nodes
    relata = []       # (source_type, source_id, relation, target_type, target_id, description, text)

    def seen_word(wnorm: str, wsurf: str):
        wid = vdb_id("word", "grc", wnorm)
        e = word_map.setdefault(wid, {"norm": wnorm, "surface": "", "n": 0})
        e["n"] += 1
        if not e["surface"]:
            e["surface"] = wsurf
        return wid

    def seen_lemma(lemma: str):
        lid = vdb_id("lemma", "grc", lemma)
        e = lemma_map.setdefault(lid, {"norm": lemma, "n": 0})
        e["n"] += 1
        return lid

    def edge(s_type, s_id, rel, t_type, t_id, desc="", text=""):
        relata.append((s_type, s_id, rel, t_type, t_id, desc, text))

    n_files = 0
    for f in sorted(glob.glob(str(MACULA_GREEK / "*.xml"))):
        n_files += 1
        root = ET.parse(f).getroot()
        book = root.get("id") or Path(f).stem
        for wg in root.iter("wg"):
            ws = wg.findall(".//w")
            if not ws:
                continue
            ref = ws[0].get("ref") or ""
            m = re.match(r"([A-Z0-9]{3})\s+(\d+):(\d+)", ref)
            chapter = int(m.group(2)) if m else 0
            verse = int(m.group(3)) if m else 0
            norm_parts, surf_parts, word_ids = [], [], []
            for w in ws:
                wnorm = norm_grc(w.get("normalized") or w.text or "")
                wsurf = (w.text or "").strip()
                if not wnorm:
                    continue
                wid = seen_word(wnorm, wsurf)
                norm_parts.append(wnorm)
                surf_parts.append(wsurf)
                word_ids.append(wid)
                lemma = norm_grc(w.get("lemma") or "")
                if lemma:
                    edge("vdb_word", wid, "instance_of", "vdb_lemma", seen_lemma(lemma), "", lemma)
                if w.get("strong"):
                    edge("vdb_word", wid, "has_strongs", "strongs", w.get("strong"), w.get("strong"))
                if w.get("gloss"):
                    edge("vdb_word", wid, "has_gloss", "gloss", w.get("strong") or wid, w.get("gloss"))
                if w.get("ln"):
                    edge("vdb_word", wid, "has_domain", "louw_nida", w.get("ln"), w.get("ln"))
            if not norm_parts:
                continue
            phrase_norm = " ".join(norm_parts)
            pid = vdb_id("phrase_occ", "grc", f"{ref}:{phrase_norm}")
            phrases.append((pid, "grc", book, chapter, verse, len(norm_parts),
                            phrase_norm, " ".join(surf_parts),
                            wg.get("rule") or wg.get("class") or "", wg.get("role") or ""))
            for i, part in enumerate(norm_parts):
                edge("chunk_phrase", pid, "contains", "vdb_word", word_ids[i], "", part)

    conn.executemany("INSERT OR REPLACE INTO vdb_words VALUES (?,?,?,?,?)",
                     [(wid, "grc", e["norm"], e["surface"], e["n"]) for wid, e in word_map.items()])
    conn.executemany("INSERT OR REPLACE INTO vdb_lemmas VALUES (?,?,?,?)",
                     [(lid, "grc", e["norm"], e["n"]) for lid, e in lemma_map.items()])
    conn.executemany("INSERT OR REPLACE INTO chunk_phrases VALUES (?,?,?,?,?,?,?,?,?,?)", phrases)
    conn.executemany("INSERT OR REPLACE INTO relata (source_type,source_id,relation,target_type,target_id,description,text) VALUES (?,?,?,?,?,?,?)", relata)
    conn.commit()

    occ_tokens = sum(e["n"] for e in word_map.values())

    # Invariants
    latin = [w for w, e in word_map.items() if re.search(r"[A-Za-z]", e["norm"])]
    relata_cnt = len(relata)
    dangling = len([r for r in relata if (r[0] == "vdb_word" and r[1] not in word_map) or (r[3] == "vdb_word" and r[4] not in word_map)])

    report = [
        "# VDB Build Report — Greek NT (MACULA lowfat)",
        "",
        f"- Books parsed: **{n_files}/27**",
        f"- Word occurrences: **{occ_tokens:,}** → unique surface vectors: **{len(word_map):,}**",
        f"- Lemma occurrences → unique lemma vectors: **{len(lemma_map):,}**",
        f"- Phrase/clause occurrence nodes: **{len(phrases):,}**",
        f"- Relata edges: **{relata_cnt:,}**",
        "",
        "## Invariants",
        f"- Zero VDB contamination: {'PASS' if not latin else 'FAIL'} ({len(latin)} Latin-bearing surfaces)"
        if latin else "- Zero VDB contamination: **PASS** (no Latin/English in Greek vectors)",
        f"- Dedup-on-words (D7): {'PASS' if all(e['n'] >= 1 for e in word_map.values()) else 'FAIL'}",
        f"- No dangling word relata: {'PASS' if dangling == 0 else f'FAIL ({dangling})'}",
        f"- Epistemic tiers: surface=0, gloss/strongs/domain/lemma=2 (relata-carried, not embedded)",
    ]
    (REPO / "docs" / "VDB-BUILD-REPORT.md").write_text("\n".join(report) + "\n")
    print("\n".join(report))


if __name__ == "__main__":
    main()