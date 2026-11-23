# Levi DB Audit (2026-11-22)

Pre-ship inventory of the brain and its sources, with rebuild-time improvements.

## Size truth (measured, not recalled)

| Thing | Size | Notes |
|---|---|---|
| `data/db/levi.db` (served) | **579 MB** | SQLite, WAL, all 84 tables+indexes |
| — embeddings column | **0 MB / 0 rows populated** | the VDB is EMPTY in this build |
| `data/src/` (ingest sources) | 586 MB | scrollmapper 297, stepbible 149, commentary 83, lxx 37 — build-time, machine-only |
| `data/sdbh|morphhb|sahd|strongs|sblgnt` | 368 MB | corpora, build-time |
| **Machine total** | **~1.5 GB** | brain + two source trees |
| **Forward projection** | **~2 GB** | + embeddings (~95 MB fp32 / ~24 MB int8), client-pack exports, backups, headroom |

So "600 MB" = today's served database; "~2 GB" = the honest future whole including
vector data and sources. Both true at different zoom levels.

## VDB status

- `verses.embedding` column exists (768-dim schema) but is **100% NULL** — the
  embedding pass never ran on this rebuild.
- Semantic search today is **FTS-backed** (`verses_fts`), not vector. Works; not vector.
- To go real: `nomic-embed-text` (Ollama) over 31,102 verses. Cost: hours once.
  fp32 = ~95 MB, int8 = ~24 MB. Defer until after the demo.

## Inventory (all tables, by size)

| Cluster | MB | Rows | Verdict |
|---|---|---|---|
| topics + its 3 indexes | ~104 | 373,712 | heavy; topic_search's cost — candidate to compress or move |
| commentary + commentary_fts | ~142 | 15,046 | FTS (85 MB) costs MORE than the text (57 MB) — drop if no commentary search |
| words + 4 indexes | ~91 | 447,368 | keep `verse`+`strong`+`lemma`; `surface` (11.6 MB) is redundant with lemma lookups |
| verses + verses_fts | ~67 | 31,102 | core, ship |
| translations | 43.6 | 280,262 | 7 parallel Bibles; prune non-KJV for the client pack, keep server-side |
| cross_refs + indexes | ~35 | 256,649 | core (the trail graph) |
| ancient_versions + lxx + aramaic | ~30 | — | core (witnesses) |
| chunks, lexicon, domains, lang_tags, characters, places, book_overlap, variants | ~35 | — | core |
| **sefirot_*, notes** | ~1 | 0–93 | **burn leftovers** — drop at rebuild (code already burned) |

## Rebuild-time improvements (apply before the VPS, zero user impact — it's generated data)

1. **Drop burned tables** — `sefirot_*`, `notes` (the burned brain's DB residue; a clean
   rebuild from the burned code won't recreate them).
2. **Drop `commentary_fts`** (85 MB) unless commentary full-text search becomes a feature.
3. **Drop `idx_words_surface`** (11.6 MB) — lemma/strong cover word_lookup.
4. **`VACUUM`** after the drops to reclaim pages.
5. **Decide embeddings explicitly**: build (nomic-embed-text) or stay FTS for the demo.
6. **Do not upload sources to the VPS** — `levi.db` alone is the server's only volume;
   `data/src` + corpora stay on the build machine.

## VPS disk sizing

- Minimum comfortably: **5 GB** (db 579 MB + swap/clap).
- Safe if embeddings + client packs + backups land: **10 GB**.