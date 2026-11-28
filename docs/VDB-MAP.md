# Levi VDB — the map (verified 2026-11-28)

One file to hold the whole shape. Counts are live numbers, not memories.

## What lives here (levi_vdb.db)

| Table | Rows | Meaning |
|---|---|---|
| `chunk_phrases` | 429,590 | **Pericopes** — clause-level chunks of the ORIGINAL text (norm + surface, lang, book/chapter/verse in USFM, grammatical role) |
| `vdb_words` | 58,645 | Deduplicated original-language words (Hebrew/Greek surface forms, norm, lang) |
| `vdb_lemmas` | 13,850 | Canonical headwords |
| `vdb_vectors` | 72,495 → **502k (cooking)** | bge-m3 fp32 vectors: words + lemmas done; **pericope vectors embedding now** |
| `relata` | 28,499,956 | The unified edge table — every connection below |
| `verse_first_phrase` | 31,153 | Canonical first pericope per verse |
| `crossref_condensed` | 256,649 | Condensed cross-reference pairs |

## The relata paths (how everything connects)

- **phrase → word** (`contains`, 5.18M edges): every pericope knows its exact
  deduped original words. THIS is the interlinear anchor the user demanded.
- **word → scholar context**: `has_gloss` (100% of words), `has_strongs`
  (99.2%), `has_domain` (91%) — lexicon definition, Strong's code, semantic
  domain. The scholar layer hangs off the words.
- **word → lemma** (`instance_of`): every form knows its headword (100%).
- **heb ↔ grc** (`lxx_equivalent`, 2.9M): Greek words know their Hebrew
  counterparts across Testaments.
- **phrase ↔ phrase** (`cross_ref`, 182k): pericopes know their reference
  neighbors.

## The invariant (the mission)

> **Every retrieval must carry its own proof.**

A semantic result is not a score. It is a **pericope in the original
language**, with its evidence chain attached: its deduped words, each word's
Strong's + gloss + domain, the verse text, and the cross-reference neighbors.
The machine ranks; the Word interprets. The chain makes score-only
misinterpretation structurally impossible: to cite, you must read.

## What semantic search surfaces (after this build)

1. Query (English) → bge-m3.
2. Rank **pericope vectors** (the phrase itself in Greek/Hebrew — no word
   aggregates, no truncation).
3. Each result = pericope + verse + its complete relata evidence chain:
   - the original text (surface form, with norm)
   - each contained word: surface, Strong's, gloss, domain
   - cross_ref neighbor pericopes
4. The AI must cite from the evidence text or stay silent.

## Files & flow

- `levi_vdb.db` — the single source VDB (host).
- `wordindex2.db` — shipped semantic artifact (words/lemmas — being
  superseded by `phrase index` when the cook lands).
- `watcher.db` — thought-watcher lookups (grams/translit; NO embeddings).
- `levi.db` — the serving Bible DB (verses, KJV, interlinear display).
