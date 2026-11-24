# Levi VDB Build Plan — for review before enactment

**Status:** DRAFT — awaiting operator sign-off. Nothing in here runs until approved.
**Goal:** make the Graph-VDB hybrid (Levi-SITREP §1b) real: originals-only vector space +
knowledge-graph enrichment + condensed cross-reference overlay, built partly from the
externally-past spec (CC BY 4.0 / PD sourcing, epistemic tiers, canonical IDs, dedup,
condensed cross-refs) but tuned to our stack and our doctrine.

## 0. The one sentence

The Bible in original languages, chunked by pericope/phrase/word (deduplicated), embedded
into a pure vector space; every meaning and relationship attached as **relata** (SQL
pointers + description + text) in the knowledge graph beside it; a condensed cross-reference
network laid on top — so you can *see* what a chunk means and how it connects.

## 1. Decisions to make BEFORE any build (sign off each)

| # | Decision | Our recommendation | Alternatives |
|---|---|---|---|
| D1 | **Vector store** | **SQLite + `sqlite-vec`** (extension, one file, in-brain, client-pack-compatible) | Qdrant / Milvus (dedicated VDB) — overkill at 31K verses / ~200K phrases; revisitable |
| D2 | **Graph store** | **SQLite relational tables as the KG** (relata = rows; this is already our architecture and the user's own "relata is just SQL pointers" doctrine) | Neo4j / Memgraph — real graph DB, heavier ops, unnecessary at our scale |
| D3 | **Embedding model** | **`BAAI/bge-m3`** (1024-d, multilingual, strong on short ancient-script text, no instruction prefix) | intfloat/multilingual-e5-large — also fine; NOT nomic-embed-text (English-centric) |
| D4 | **Precision** | fp32 now (~95 MB) → quantize later if client-pack needs it | int8/bf16 from day one |
| D5 | **Cross-ref graph home** | Same SQLite, `cross_ref_spans` + condensed `cross_ref` rows | Layer-3 external network |
| D6 | **Chunk boundaries** | Pericopes (MASORETIC + SBLGNT + BSB) + MACULA constituents 2–35 tokens + single-word clauses + words + lemmas | — (matches spec) |
| D7 | **Dedup scope** | **WORDS ONLY.** "shalom" appearing 800 times = 1 vector. Phrases/pericopes are occurrence nodes (each is positional and unique); they attach to their deduped words via `CONTAINS` relata. Lemmas dedup as dictionary headwords. | Spec's "dedup every granularity" rejected on 2026-11-23. |

## 2. Data sources (procurement checklist — verify then ingest)

License ledger FIRST; nothing touches the DB before its license is recorded.

| Source | For | License | Fetch |
|---|---|---|---|
| MACULA Hebrew | OT syntax trees, phrases, morphology | CC BY 4.0 | github.com/Clear-Bible/macula-hebrew |
| MACULA Greek | NT syntax trees, Louw-Nida | CC BY 4.0 | github.com/Clear-Bible/macula-greek |
| STEPBible TAHOT/TAGNT/TVTMS | disambiguated Strong's, variants, versification map | CC BY 4.0 | github.com/STEPBible/STEPBible-Data |
| morphhb | WLC + Masoretic פ/ס markers | CC BY 4.0 | github.com/openscriptures/morphhb |
| SBLGNT | critical GNT + paragraph breaks | CC BY 4.0 | github.com/LogosBible/SBLGNT |
| BSB | modern pericope titles + word alignments | Public Domain | berean.bible |
| TSK (SWORD/scrollmapper) | phrase-anchored cross-refs (~500K) | Public Domain | CrossWire `TSK` / scrollmapper |
| OpenBible.info cross-refs | weighted pairs (344,799) | CC BY 4.0 | openbible.info |
| NuBerea intertextuality/segments | typed intertextuality + spans | CC BY 4.0 | Hugging Face `NuBerea/*` |
| BDB (HebrewLexicon) | OT lexicon | PD (CC BY 4.0 mirror) | openscriptures/HebrewLexicon |
| Abbott-Smith / Dodson | NT lexicon | Public Domain | TEI + tables |

**Hard licence guardrails (from the source research — keep them):**
- NO `ETCBC/bhsa` (CC BY-NC), NO `OpenGNT` (CC BY-SA), NO STEPBible `TBESH` long-`Meaning` column (derived from Abridged BDB).
- Every vendor/attribution line goes into a `source_registry` table and a `NOTICE` file.

## 3. Canonical IDs, normalization, epistemic tiers (port verbatim from the spec)

- Versification spine via STEPBible `TVTMS` (WLC ↔ SBLGNT ↔ English zero-drift — resolves PSA superscriptions, Joel 2–3, Mal 3–4).
- IDs: `tok:` / `syn:` / `per:` / `lem:` / `vdb:{granularity}:{lang}:sha256(norm)[:24]`.
- Normalization: Hebrew NFC, strip cantillation, retain niqqud + consonantal skeleton; Greek NFC, strip apparatus markers, retain accents/breathings, lowercase (case only for phrases/pericopes).
- `epistemic_tier` on everything: 0 text → 1 manuscript structure → 2 linguistic analysis → 3 editorial synthesis. Zero NULLs.

## 4. Build stages (idempotent, halt on invariant failure)

1. **Pilot first (non-negotiable):** Genesis + John. Full pipeline end-to-end on two
   books before the 66-book run — validates sourcing, ID spine, dedup, embeddings,
   relata, and cross-ref condensation cheaply.
2. Token spine + lemma dictionary (66 books).
3. Syntax trees + pericope layers (MASORETIC / SBLGNT / BSB).
4. VDB materialization: **dedup words (and lemmas) only** by `vdb_id`; phrases/pericopes become occurrence nodes that `CONTAINS`-relata their words. Embed, write `:VectorAnchor` relata.
5. Lexical enrichment (BDB, Abbott-Smith, Dodson, Louw-Nida). MACULA's Hebrew→Greek word alignments are kept as **lexical hints only** (`align_greek_hint`) — by operator decree the Septuagint is never a channel: it is a lossier witness, not The Truth.
6. Condensed cross-reference overlay (phrase-anchor resolution → min-covering SyntaxNode, Jaccard ≥ 0.80 → composite_weight + epistemic_tier).

## 5. Mandatory invariants (spec's five, kept)

1. Zero Latin/English or gloss/cross-ref fields in any VDB payload.
2. COUNT(VDB vectors) ≡ COUNT(VectorAnchor relata), per granularity.
3. Zero dangling cross-refs; versification drift checked on the known traps.
4. Condensed-edge uniqueness — one edge per (source, target).
5. `epistemic_tier` never NULL.

## 6. What we do NOT build yet (explicitly deferred)

- Emethelim guard dogs (section 1b of the sitrep) — after the main DB exists.
- Official-studies embedding pipeline — the DB lands first, then doctrine on our schedule.
- Relata for every *other* channel — the cross-ref overlay is the template; the rest copy it later.

## 7. Open risks to resolve in the pilot

- `NuBerea` Hugging Face provenance/quality (exists? complete? licenses truly as posted?) — verify before trusting.
- BSB word-alignment table completeness — the phrase-anchor bridge depends on it; if gaps, fall back to verse-level spans with `span_precision="verse"`.
- Embedding quality on vocalized Biblical Hebrew — measure nearest-neighbor sanity on the pilot before committing the model.
- Storage: ~225 MB chunked corpus dedup + ~95 MB fp32 vectors + indexes → **expect 0.5–0.8 GB added** to the brain (fits the audited 10 GB disk plan).

## 8. Enactment gate

Nothing here executes until the operator reviews D1–D6 + this plan and says "go." First
artifact on approval = Stage 1 pilot (Genesis + John) with its invariants printed as a
build report, for review, before the 66-book run.