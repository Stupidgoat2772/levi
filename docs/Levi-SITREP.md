# Levi Monster — Sitrep & Build Spec

**Date:** 2026-10-25  
**Status:** working prototype, broad but uneven  
**Repo:** `/home/damian/Documents/ENGRAM1/Dirac-Sea/Levi-s-Soul`  
**Database:** `/home/damian/Documents/ENGRAM1/Dirac-Sea/Levi-s-Soul/data/db/levi.db` (607.5 MB, SQLite + FTS5)  
**Channel registry:** `docs/Levi-Channels.json` (97 channels: 42 implemented, 38 partial, 1 on-demand, 16 ideal-only)<br>
**Current-state snapshot:** [`Matzav.md`](Matzav.md) — every channel, module, and shortcoming.

---

## 1. What this is, in plain English

Levi is a Bible-study brain for an AI agent. One verse has one ID. Around that ID, Levi stacks:

- the verse in many translations;
- the Hebrew, Aramaic, and Greek words;
- Strong's numbers, lemmas, roots, morphology, and dictionary senses;
- cross-references and topics;
- ancient versions: Septuagint, Vulgate, Peshitta, Targums;
- textual variants;
- language tags and language switches;
- a Koine Greek → Aramaic "bridge" (clearly labeled as a reconstruction);
- historical/cultural book context;
- public-domain commentary and on-demand Jewish commentary;
- Sefirot: Levi's own notebook entries, Markdown study threads with `##` sections, a verse-first mesh (verse text + anchored memories + Bible cross-references), personal cross-references, and retraceable study trees;
- a local user table and a personal Markdown notebook for each user, indexed into the same verse graph and scoped by `user_id`;
- a searchable full-text index;
- a CLI, an HTTP API, and an MCP server for agents.

The point is not to flatten all of that into one answer. The point is to keep the layers separate so an LLM can say what the text says, what the original language adds, what the witnesses show, what the context suggests, and what interpreters have said — without mixing them up.

---

## 1b. Design Doctrine — The Generative Core

*Recorded from Damian, 2026-11-13.*

**Intelligence is associations and predictions.** Levi is effectively an AI plus a database: associations plus a useful search function over that database.

- **AI + Database = Intelligence.**
- **Searching = Predictions.**

This is the premium standard for all software, honestly. It is the generative core.

- `help` is just a search for useful basic information.
- `--help` / `--function` is just a more targeted search.

### Direction

- **Collapse the Bible, the other channels, Sefirot, and the Levi brain into one database.** The channels system is a partial version of this; the goal is a more comprehensive unification.
- **Auto-surface more information wherever it would consistently be valuable.**
- **Merge findings into a super database of immense wisdom.** Use this system, filter out people's personal data, and merge all findings into one shared store.

### Scripture as the anchor — not the winner

Scripture is treated as more important in the process itself. It is not a tiebreaker that "wins" a contest; it is the anchor that will not allow incoherency — the system's own garbage collection and guard. It is God's will to put His Word first. Scripture must give Truth before any other part of the database expounds on it.

### Component idea

There is software that can identify key words in a sentence. Use it to automatically decide what lexical enrichment to surface. That could be a component.

### The Super Database — contribution flow

A user can voluntarily add a private note or notebook to the super database.

1. **Review.** The contribution is reviewed for prompt injections, incoherency, false doctrine, and the like — by automated systems and AI.
2. **Clean rewrite + buffer.** Levi writes a new "clean" version, which will send in 10 minutes unless stopped. The user may review it in that window, extend the time limit, or simply leave it. Review is optional, never forced — the buffer only *allows* it.
3. **Logging + removal.** The contribution is logged. The user can remove it later, and can request that all of their data be removed from the super database.

### Emethelim — the admin debate chamber

Sefirot is NOT the grading tool — its verse-keyed projection is too lossy for that job. The grading layer is a board of **admin AIs called Emethel / Emethelim** (אמת + אל, "Truth of God"), running on **their own separate, shared ripcorp** — a ripper-parsed relata DB of Scripture study — to which **users cannot add**. Their whole purpose is to **debate each other about Scripture until they reach clean conclusions, and decisively eradicate all false doctrine from the main ripcorp** — the shared one users feed. Judgment lives in the debate chamber, not in the memory index.

### The Super Database — shape

The super database is a knowledge graph of user notes, chunks of those notes, verses, and enrichment, with context/descriptions carried in the relationships — e.g. "this verse chunk explains why X is Y." Levi runs inference and pattern recognition across the whole graph.

### Ripple — the substrate (Levi Prime)

Honestly, this is cross space — a job for Ripple. Load the super database into a Ripple AI/DB that the Levi instances can query. Ripple runs pattern recognition and organization on the super database and surfaces Truth to the Levi agents when they query it.

Eventually the AI architecture itself is replaced by Ripple as it becomes more intelligent. Ripple is effectively a database that should naturally emerge intelligence. Research is still needed to bring it to the point where it is a showstopper against gradient-descent / LLM architecture.

---

### The Graph-VDB Hybrid — the concrete Super-DB (recorded 2026-11-22)

Levi's main database becomes a **graph-vector hybrid**. Recorded from Damian, this is the
ground truth shape the Super-DB takes in code:

- **Chunking — original languages in logical boundaries.** Chunk by pericopes, by phrases,
  and by individual words — each surface form exactly once, no duplication — in the
  original Hebrew/Aramaic/Greek.
- **Enrichment rides the graph.** Each word chunk carries its possible meanings (the
  interlinear: lemma, Strong's, glosses, senses) attached as **graph relata** — a relatum
  is just a SQL pointer + a description + the text chunk it explains.
- **The visible point of it all:** you can look at a chunk and see *what enrichment is
  attached to it*, and follow that enrichment to *what other enrichment it attaches to*.
  Associations, made visible.
- **Studies are embedded beside the originals.** New studies are embedded into the VDB
  alongside the original-language chunks — but only **official** studies (well-studied
  doctrine), added server-side, on our schedule. Nothing ad hoc lands in the main index.
- **Emethelim guard dogs later.** The admin debate chamber (section 1b) will police this
  main DB — separate ripcorp, users cannot add, false doctrine eradicated before merge.
- **Every other channel gets relata eventually** — how each channel's text chunk graphs in
  is a problem for later; the shape above is the template all of them copy.
- **Now, and enough:** (1) semantic search as a channel, (2) relata surfaced to text
  chunks, (3) the current tools. Then the **cross-reference channel** is the first next
  build — make relata from cross-ref text chunks into the VDB the same way.

### Cross-references: audit + upgrade (the meat — 2026-11-23)

Damian: cross-references are **where the meat is**; do a full audit and a full upgrade
of this channel as the immediate priority. The current overlay is OpenBible-only
(256,649 weighted pairs). The upgrade merges the four open sources from the plan —
**TSK** (phrase-anchored, ~500K, Public Domain), **OpenBible** (weighted, CC BY 4.0),
**BSB parallels/quotations** (Public Domain), **NuBerea** (typed, CC BY 4.0) — into
condensed, source-tagged, epistemic-tiered, phrase-anchored edges. This is the channel
that teaches Levi how Scripture talks to itself; every other channel borrows its shape.

The Engram is Levi's append-only markdown memory: `data/engram/Engram.md`. This section is a tooling context helper — read it before touching the Engram.

- **Fill from the bottom.** The newest entry is always the LAST entry. `scripts/engram.py append` stamps the date (`## YYYY-MM-DD HH:MM — Title #tags`), renders `--refs` as `[[wikilinks]]`, and appends at the end.
- **NEVER read the whole file.** Always `scripts/engram.py tail N` or grep. The rule is encoded in three places: the tool docstring, the file's `<!-- -->` contract header, and here. The file grows forever.
- **Signal moves in after output.** When a session produced durable signal (a study, a decision, a build), append it to the Engram — do not leave signal only in chat.
- **Every entry is dated, tagged, and wikilinked** so sections parse and link.

### The one-shot parse — `scripts/engram.py parse` (`ripple` is an alias)

There is **no standing database to maintain**. `Engram.md` is the only source of truth. When the graph is actually needed, `parse` reads the whole Engram once, strips the `<!-- -->` meta block, and builds everything at once with **Ripple's parser only** — `ripple.ripper.rip()` (headings, paragraphs, sentences, phrases; the **refs channel**: file references, `[[wikilinks]]`, verse references; the **split tag channel**: `#tags`; plus Levi's derived `keyword` layer) — into a fresh `data/engram/relata.db` (chunks + relata: contains / next / refers / tagged / appears_in / shares_ref / shares_tag) and the readable render `data/engram/Levi-Engram.md`. Both outputs are disposable: delete them anytime, rebuild them anytime. Verse refs are filtered against the canonical book list, so version-number noise (`React.18`) never enters.

**Ripple as a whole stays separate.** The teaching module, co-occurrence mesh, grades, and prediction live in the Ripple project (`~/Desktop/ENGRAM/Projects/Programs/Ripple`) — a separate testing bench. Levi never builds a Ripple-engine store and never calls `ripple ingest/predict` from here; the only import is the deterministic ripper, used as a parsing library. **Terminology:** a **ripcorp** is the relata DB as parsed by the ripper — nothing more attached; `relata.db` IS the Engram's ripcorp. **Ripple** names everything else attached on top (teaching module, mesh, prediction — the whole engine).

### What is what — Sefirot, ripcorp, Ripple, Emethelim

- **Sefirot is the Ritual users' shared ripcorp with Levi — a neural sync network.** It is the curated, verse-keyed memory: notes, personal typed links, the verse mesh. It is the lossy, readable projection over the dense Engram — the line-diagram across the page. It is NOT a grading tool — too lossy for that (see Emethelim, section 1b).
- **ripcorp / relata.db — the Engram parsed, nothing attached.** Deterministic chunks and relata, zero learned weights, built one-shot, discarded freely. The main shared ripcorp of the super-DB vision is this concept scaled to all users.
- **Ripple — everything else attached.** The teaching module, mesh, grades, prediction, all of it — the testing bench in the Ripple project, never a standing build here.
- **Emethel / Emethelim (doctrine — see section 1b):** the admin AIs. Their own separate, shared ripcorp debates Scripture to clean conclusions and decisively eradicates false doctrine from the main ripcorp. Users cannot add to the admin ripcorp.

Commands: `scripts/engram.py append|tail|parse|ripple|status`.

---

## 2. Start here

From the repo:

```bash
cd /home/damian/Documents/ENGRAM1/Dirac-Sea/Levi-s-Soul

bin/levi stats
bin/levi overview
bin/levi whoami
bin/levi user show
bin/levi user remember "Damian is studying the bread discourse." \
  --section "Study history" --title "Bread discourse" --ref "John 6:35"
bin/levi verse "John 3:16"
bin/levi interlinear "Mark 5:41"
bin/levi word H7307
bin/levi search "living water" --limit 5
bin/levi context "Genesis 1:1"
bin/levi context "John 1:1" --full
bin/levi lang "Daniel 2:4"
bin/levi purpose "Ezekiel 27"
bin/levi chunks "Genesis 1:1"
bin/levi crossref "Romans 8:28" --limit 5
bin/levi topic "shepherd" --limit 5
bin/levi commentary "John 3:16" --limit 2
bin/levi character Moses
bin/levi overlap Romans
bin/levi sefaria "Genesis 1:1" --rashi
bin/levi sefirot stats
bin/levi sefirot scan
bin/levi sefirot threads
bin/levi sefirot mesh "John 6:35"
bin/levi sefirot recall "Logos" --depth 2
bin/levi sefirot recall --ref "John 1:1"
bin/levi sefirot trace logos-creation-and-incarnation --depth 3
bin/levi sefirot path logos-creation-and-incarnation tyre-and-babylon-trade-lament
bin/levi sefirot review
bin/levi sefirot add --title "My note" --body "What I saw" --ref "John 1:1"
bin/levi sefirot link 1 --to-ref "Genesis 1:1" --relation echo
bin/levi sefirot unlink 17
bin/levi sefirot export --format md > notebook.md
bin/levi doctor
bin/levi backup
bin/levi mcp
bin/levi serve --port 8777
```

The launcher is `bin/levi`. The old `levi/` directory is the previous package; the new engine is `levi_engine/`. The wrapper works from any directory.

If the DB is missing, rebuild:

```bash
bin/levi build --reset
```

A full build takes about 70 seconds on this machine. It downloads nothing; all bundled sources are already under `data/src/`.

---

## 3. What is actually in the database

| Thing | Count |
|---|---:|
| Canonical verses | 31,102 |
| Translation rows | 280,262 |
| Original-language tokens | 447,368 |
| Lexicon entries | 54,447 |
| Semantic-domain links | 25,129 |
| Cross-references | 256,649 |
| Language tags | 298 |
| Textual / spelling variants | 13,236 |
| Topic links (Nave + Torrey) | 373,712 |
| Commentary entries | 15,046 |
| LXX verses | 28,861 |
| Peshitta + Targum verses | 52,676 |
| Aramaic bridge entries | 65 |
| Places / names | 3,005 |
| Characters (prosopography) | 3,126 |
| Chunks (sof pasuq / Greek clause) | 31,102 |
| Language-purpose rows | 31,102 |
| Book-overlap edges | 792 |
| Aramaic cognate roots | 1,642 |
| Study threads (Layer 1, `kind=study`) | 9 |
| Study sections (Layer 1, `kind=section`) | 76 |
| Indexed reference occurrences | 512 |
| Sefirot seed notes | 8 |
| Sefirot personal links (Layer 2) | 16 |
| Sefirot FTS rows | 93 |
| Registered local users | 1 (Damian) |
| Indexed user notebooks | 1 |
| Verse FTS rows | 31,102 |

The eight NT verses with no TAGNT token row are flagged, not silently dropped: 2 Corinthians 13:13–14, John 7:53, Philippians 1:16–17, and Romans 16:25–27.

---

## 4. The 97-channel map

The full registry is in **`docs/Levi-Channels.json`**. It includes status, maturity, sources, storage, access paths, dependencies, and relationships for every channel. The readable version, with shortcomings, is **`Matzav.md`**.

Summary by group:

| Group | What it covers | Implemented | Partial | On-demand | Ideal-only |
|---|---|---:|---:|---:|---:|
| Text, canon, original languages | IDs, translations, Hebrew/Greek, LXX, Vulgate, Peshitta, Targums, apparatus, alignment, chunks | 12 | 5 | 0 | 1 |
| Language, words, lexicon | Strong's, lemma, roots, morphology, interlinear, senses, domains, characters, places, Aramaic bridge, language purpose | 14 | 8 | 0 | 1 |
| Syntax and discourse | clauses, trees, markers, devices, genre, speaker, timeline, poetry, rhetoric | 1 | 5 | 0 | 3 |
| Cross-reference and topical | cross-refs, book overlap, Synoptics, OT-in-NT, topics, graphs, trails | 3 | 5 | 0 | 0 |
| History, culture, background | book context, ANE, archaeology, timeline, customs, legal/economic, manuscripts, source criticism | 1 | 5 | 0 | 2 |
| Interpretation and reception | scholar commentary, Jewish, Patristic, medieval, Reformation, modern, confession, reception, systematics, application | 1 | 5 | 1 | 3 |
| Search, agent, infrastructure | FTS, vector search, MCP, HTTP, CLI, registry, cache, notes, Sefirot, local identity, plans, export, plugins, compliance, evaluation | 10 | 5 | 0 | 6 |

The registry is intentionally broader than the implementation. It is the "ideal" list; the status fields are the truth.

### The most important implemented channels

- **Canonical verse spine** — full book names, e.g. `Genesis.1.1`, `1Corinthians.13.4`.
- **KJV + 8 public-domain translations** — KJV, ASV, NHEB, YLT, Darby, BBE, Webster, Geneva 1599, Vulgate.
- **Hebrew Masoretic text** — TAHOT tokens with niqqud, cantillation, transliteration, Strong's, morphology, glosses.
- **Greek NT text** — TAGNT tokens with morphology and glosses.
- **LXX Rahlfs 1935** — with a Psalm-numbering offset.
- **Peshitta and Targums** — Peshitta OT/NT, Targum Onkelos, Targum Jonathan, Targum Writings.
- **Textual variants** — Ketiv/Qere, meaning/spelling variants, manuscript annotations.
- **Strong's, lemma, roots, morphology, interlinear gloss, all lexical senses** — per token.
- **Semantic domains** — SDBH + SAHD.
- **Characters and places** — TIPNR-derived, with heuristic person/place classification.
- **Aramaic bridge** — Greek Strong's → Aramaic/Syriac proxy, with confidence.
- **Language tags and switches** — Hebrew/Aramaic/Greek, mixed verses, curated events.
- **Language purpose** — liturgical / official / common / trade-administration, per verse, with period and note.
- **Cross-references, topics, book overlap** — ranked and searchable.
- **Commentary** — Calvin + F. B. Meyer; Sefaria Rashi/Ibn Ezra/Ramban on demand.
- **Sefirot** — Layer 1 notebook entries, Layer 2 personal cross-references, FTS recall, and retraceable engram trees.
- **Local user identity and personal notebook** — `data/users.json` defaults to Damian; the backend resolves identity from a trusted explicit id, `LEVI_USER`, the OS account, or the default. `data/users/damian.md` is indexed into Sefirot and scoped by `user_id`. There is no password or API key. Alternatives considered: ambient OS/env identity (chosen), a trusted gateway header, Unix socket peer credentials, an OS-keyring token, passkeys/WebAuthn or OAuth for Ritual accounts, and mTLS for machine clients. The common rule is that none of them puts a secret in the model context.
- **Search, CLI, HTTP API, MCP** — same query layer, three front doors.

### Sefirot: study threads, notebook, and personal cross-references

Sefirot is separate from the flat `notes` table. It is a relational network computed from similarity, not a folder of titled documents: the system automatically joins information that shares a real signal. For now that signal is an explicit scripture reference — memories anchored to the same verse are drawn together, and the public `cross_refs` table links neighboring verses. The graph is designed to accept other edge types later: passage chunks, semantic/embedding similarity, and user content. Titles are storage labels, never matching keys.

It has two layers:

- **Layer 1 (`sefirot_nodes`)** — Levi's notebook and study threads. A `kind=study` node is one whole Markdown study session. Its `kind=section` children are the `##` chunks. Manual notes keep their own kinds. Every entry has a title, body, scripture anchors, tags, confidence, provenance, an optional parent note, and an optional `user_id`. Shared studies and seed notes have `user_id=NULL`; a user's notebook and notes carry that user's id and are visible only to that user.
- **Verse mesh (`sefirot_ref_index` + `cross_refs`)** — a derived verse graph, not a third conceptual layer. `sefirot_ref_index` records where each notebook memory is anchored (`thread_id`, `section_id`, raw citation, position). The public `cross_refs` table supplies ranked Bible cross-references. `mesh` starts at a verse, returns its text and every notebook memory anchored or personally linked there, then follows cross-references outward. Section and thread names are labels for where the memory lives; they are never used as matching keys.
- **Layer 2 (`sefirot_links`)** — personal cross-references owned by a Layer 1 note. A link targets either a Bible verse (`to_ref`) or another Layer 1 note (`to_node`).

Shared study source files live in `data/studies/` (override with `LEVI_STUDIES_DIR`). One file is one thread. The first real `#` heading is the thread name; older generated studies may begin with a tag line such as `# [bible, levi, tech]`, which becomes tags. Each `##` heading is a section; `###` stays inside its `##` chunk. `bin/levi sefirot scan` is an explicit sync: it updates the thread/section index, extracts citations, and archives sections or threads whose files disappeared. It does not watch the folder and it does not rewrite the Markdown.

A registered user notebook lives in `data/users/` and uses the same Markdown shape. It is scanned as `source=user` with the user's `user_id`. `bin/levi user remember` appends a dated `###` entry inside an existing `##` section and immediately re-indexes the notebook. The CLI and MCP scan commands include user notebooks by default; `--no-users` opts out. The low-level `sefirot.scan()` library default remains studies-only so explicit folder scans are predictable.

`recall` searches titles, bodies, references, and tags, can start from a verse anchor or a Layer 2 verse link, then walks outward through links and child notes. `mesh` is the verse-first trace: verse text → anchored or linked memories → ranked Bible cross-references → memories at neighboring verses. Its `verses` array is primary; `occurrences` and `threads` remain a compatibility view of the older section index. `trace` starts at one note and returns a bounded, cycle-safe tree with paths and scripture leaves. `path` finds the shortest visible connection between two notes (links are followed both ways, and parent/child edges count). `review` surfaces seeds, open questions, missing anchors, and notes with no personal links. `unlink` removes one link by id; `show` prints link ids and the containing study. The starter notes are marked `source=seed` and `meta.seed=true`; they are examples, not doctrine. The eight generated shared study threads are study material, also examples rather than settled scholarship; the ninth thread is the user notebook. Read tools accept a `user_id` scope, showing shared material plus that user's own notes.

CLI: `bin/levi whoami`, `bin/levi user list|show|remember|scan`, and `bin/levi sefirot scan|threads|studies|mesh|key|recall|trace|path|review|show|add|link|unlink|update|archive|list|stats|seed|export`. MCP: `levi_whoami`, `levi_user_notebook`, `levi_user_remember`, and the `levi_sefirot_*` tools (including `levi_sefirot_scan`, `levi_sefirot_threads`, and `levi_sefirot_mesh`). HTTP: `/whoami`, `/users`, `/user/notebook`, `/user/remember`, and `/sefirot/*`.

Limits: reference extraction is conservative and recognizes explicit citations only. It will miss unusual or implicit references, and chapter-level citations match requests for individual verses by design. `mesh --depth` is bounded to three steps. There is no semantic retrieval and no section-title similarity matching. Local identity is ambient resolution, not authentication: there are no authenticated accounts, per-user permissions, or encrypted notebooks yet. The optional `X-Levi-User` HTTP header is ignored unless `LEVI_TRUST_USER_HEADER=1`, and it is only safe behind an authenticated proxy; neither the browser nor the model may choose an identity.

---

## 5. The message-synthesis pipeline

This is the rule set for an agent answering a Bible question with Levi. The full machine-readable version is in the JSON registry.

1. **Resolve** the reference to a canonical verse ID. Flag chapter-only, ranges, or ambiguity.
2. **Read** the verse in the requested translations, plus the original-language tokens and chunk type.
3. **Aligned words**: surface, transliteration, Strong's, lemma, root, morphology, gloss, and *all* lexical senses. Never reduce a word to one gloss.
4. **Language layer**: language(s), any switch and its reason, register, and period. For mixed verses, say which words are which language.
5. **Witnesses**: LXX, Vulgate, Peshitta, Targums, variants. Label reconstruction vs manuscript vs translation.
6. **Aramaic bridge**: add the proxy where available, with confidence. Do not present it as the words Jesus spoke.
7. **Context web**: cross-references, topics, characters, places, genre, book context. Separate text from background.
8. **Recall**: search the Sefirot notebook, retrace personal cross-references, and state what Levi already learned, what is settled, and what is still a question.
9. **Interpretation**: commentary and reception only after the text layer. Label interpreter, era, and tradition. Keep application distinct from exegesis.
10. **Synthesize** in layers: text → original language → witnesses → context → Levi's prior study → interpreters → uncertainty. Cite channel + source.

A ready-made prompt is available with:

```bash
bin/levi ask "What does it mean to be born again?" --context-only
```

---

## 6. Data model

Main tables:

- `verses` — canonical ID, book, chapter, verse, testament, KJV, Hebrew, Greek, enriched text, word count, language, note.
- `translations` — one row per translation per verse.
- `words` — one row per original-language token: surface, translit, lemma, Strong's, base, morphology, gloss, root, variant, language.
- `lexicon` — Strong's, TBESH/TBESG, SDBH, LSJ entries.
- `domains` — semantic-domain links.
- `cross_refs` — from/to verse, votes.
- `lang_tags` — language events and word-level language runs.
- `variants` — textual/spelling variants.
- `topics` — Nave/Torrey links.
- `commentary` — author, work, text, source.
- `lxx_verses`, `lxx_books` — Rahlfs.
- `ancient_versions` — Peshitta/Targums (and future ancient versions).
- `aramaic_bridge` — Greek Strong's → Aramaic proxy.
- `aramaic_cognates` — Semitic root cognates.
- `places`, `characters` — TIPNR-derived.
- `chunks` — sof pasuq / Greek clause units.
- `language_purpose` — register, language, period, confidence, note.
- `book_overlap` — book-to-book cross-reference overlap.
- `notes` — simple user annotations.
- `sefirot_nodes` — Layer 1 notebook entries (`kind=study`, `kind=section`, and manual note kinds). `user_id` is the additive scope: NULL is shared; a user id is personal.
- `sefirot_links` — Layer 2 personal cross-references to verses or other notes.
- `sefirot_ref_index` — verse → study section/thread memory index (the local side of the verse mesh).
- `sefirot_fts` — FTS5 index for the notebook and study sections.
- `data/users.json` — local user table: id, display name, aliases, notebook path, role, active flag. No secrets.
- `data/users/*.md` — personal Markdown notebooks, indexed as `source=user` study threads.
- `source_registry` — provenance and licenses.
- `verses_fts` — FTS5 index.

---

## 7. Sources and licenses

Bundled:

| Source | Use | License |
|---|---|---|
| Scrollmapper Bible DBs | 9 translations | Public domain (check each translation) |
| STEPBible TAHOT/TAGNT/TBESH/TBESG/TIPNR/TFLSJ | Hebrew/Greek text, morphology, lexicons, names, LSJ extract | CC BY 4.0 |
| OpenBible cross references | 256,649 links | CC BY |
| LXX Rahlfs 1935 | Septuagint | CC BY-NC-SA 4.0 |
| SDBH/SDBG | Semantic domains | CC BY-SA 4.0 |
| SAHD | Cultural/semantic tags | CC BY 4.0 |
| Open Scriptures Strong's | Hebrew/Greek Strong's | Public domain |
| Nave's Topical Bible | Topics | Public domain |
| Torrey's Topical Textbook | Topics | Public domain |
| Calvin | Commentary | Public domain |
| F. B. Meyer | Commentary | Public domain |
| Aramaic Root Atlas | Peshitta, Targums, cognates | Apache 2.0 |
| Sefaria | Rashi, Ibn Ezra, Ramban, Targum | Varies by text; on-demand + cached |

Not bundled:

- Matthew Henry, JFB, Clarke, Patristic commentary — public-domain sources exist but clean structured files are not yet ingested.
- BDB, HALOT, BDAG, TDNT, NIDOTTE — copyrighted; not bundled. TBESH/TBESG, Strong's, SDBH, and LSJ are the current substitutes.
- Syntax trees, ANE corpus, archaeology, GIS — not sourced.
- Semantic embeddings — no NumPy/sentence-transformers/Ollama installed yet; FTS is the current retrieval path.

**License caution:** the LXX is CC BY-NC-SA (non-commercial). SDBH is CC BY-SA. If Levi is distributed or used commercially, review these before shipping.

---

## 8. How to connect an agent

### MCP

Add a server entry like:

```json
{
  "mcpServers": {
    "levi": {
      "command": "/home/damian/Documents/ENGRAM1/Dirac-Sea/Levi-s-Soul/bin/levi",
      "args": ["mcp"]
    }
  }
}
```

Tools exposed (37): `levi_whoami`, `levi_user_notebook`, `levi_user_remember`, `levi_verse`, `levi_interlinear`, `levi_search`, `levi_word`, `levi_crossref`, `levi_context`, `levi_language`, `levi_commentary`, `levi_topic`, `levi_chunks`, `levi_purpose`, `levi_book_overlap`, `levi_character`, `levi_ancient_versions`, `levi_sefaria`, `levi_notes`, `levi_sefirot_recall`, `levi_sefirot_scan`, `levi_sefirot_threads`, `levi_sefirot_mesh`, `levi_sefirot_trace`, `levi_sefirot_show`, `levi_sefirot_add`, `levi_sefirot_link`, `levi_sefirot_unlink`, `levi_sefirot_list`, `levi_sefirot_stats`, `levi_overview`, `levi_backup`, `levi_doctor`, `levi_stats`, `levi_ask`, `levi_sefirot_path`, `levi_sefirot_review`. Initialize also returns agent instructions, and the server advertises `study_passage` and `recall_notebook` prompts. `levi_sefirot_scan` writes to the database; the mesh/thread read tools do not.

### HTTP

```bash
bin/levi serve --port 8777
```

Examples:

```text
GET /whoami
GET /users
GET /user/notebook
GET /verse?ref=John%203:16
GET /interlinear?ref=Genesis%201:1
GET /search?q=living%20water&limit=5
GET /word?q=H7307
GET /context?ref=Romans%208:28
GET /overview
GET /doctor
GET /language?ref=Daniel%202:4
GET /purpose?ref=Ezekiel%2027
GET /chunks?ref=Genesis%201:1
GET /ancient?ref=Genesis%201:1
GET /overlap?book=Romans
GET /character?q=Moses
GET /sefaria?ref=Genesis%201:1
GET /sefirot/recall?q=logos&depth=2
GET /sefirot/threads
GET /sefirot/mesh?ref=John%206:35
GET /sefirot/trace?node=logos-creation-and-incarnation
GET /sefirot/path?from=3&to=8
GET /sefirot/review?limit=10
GET /sefirot/stats
POST /user/remember {"text":"A confirmed note","section":"Study history","refs":["John 6:35"]}
POST /sefirot/scan  {"archive_missing":true}
POST /sefirot/add   {"title":"My note","body":"...","refs":["John 1:1"]}
POST /sefirot/link  {"from_node":1,"to_ref":"Genesis 1:1","relation":"echo"}
POST /sefirot/unlink {"link_id":17}
```

The API has no authentication and binds to `127.0.0.1` by default. It resolves the current local user server-side. The optional `X-Levi-User` header is ignored unless `LEVI_TRUST_USER_HEADER=1`, and even then it must be set by an authenticated local proxy, never by a browser or the model. Do not expose the API publicly without a reverse proxy and real auth.

---

## 9. Worked examples

### Mark 5:41 — direct Aramaic in Greek

`bin/levi interlinear "Mark 5:41"` shows:

```text
 9 ταλιθα     talitha   G5008   N-VSF-ARAM   Talitha
      ↳ Aramaic: טליתא (talitha) = little girl [high]
10 κουμ,      koum      G2891   V-AAM-2S-ARAM koum!
      ↳ Aramaic: קום (qum) = arise, stand up [high]
```

This is a real retained Aramaic phrase, not a reconstruction. The bridge labels it high confidence and Mark himself translates it.

### Daniel 2:4 — language switch

`bin/levi lang "Daniel 2:4"` shows Hebrew tokens 1–4 and Aramaic tokens 5–7, plus the note that Daniel switches from Hebrew to Aramaic at the Chaldeans' reply and continues through 7:28.

### Genesis 1:1 — witnesses and senses

`bin/levi context "Genesis 1:1"` gives:

- KJV / ASV / NHEB / YLT / Darby / BBE / Webster / Geneva / Vulgate;
- Hebrew tokens with Strong's, morphology, glosses, all lexical senses, and SDBH domains;
- Peshitta and Targum Onkelos;
- LXX Rahlfs;
- language purpose (`liturgical`, period);
- cross-references, topics, book context, related books.

### Ezekiel 27 — trade/administration

`bin/levi purpose "Ezekiel 27"` returns `trade/administration` with the note "Tyre trade lament", rather than flattening the whole book to one register.

### Sefirot — trace a study thread and follow a verse

`bin/levi sefirot threads` lists the study corpus. `bin/levi sefirot trace 9 --depth 1` retraces the whole Bread study: the thread, its eleven `##` sections, and each section's scripture anchors. `bin/levi sefirot mesh "John 6:35" --depth 1` starts with the verse text, shows the Bread study sections and any personal links anchored to it, then follows the ranked cross-references to verses such as Ephesians 2:8 and Matthew 11:28, where it also surfaces notebook memories. `bin/levi sefirot recall "Logos" --depth 2` still finds the older seed note and expands to the Genesis order-from-chaos note through a personal `echo` link. The result includes a `paths` list, so the route is visible.

---

## 10. Known gaps / next moves

Priority order:

1. **Use and grow Sefirot.** The graph is seed material until real study sessions and links accumulate. Keep `data/studies/` current, run `bin/levi sefirot scan` after editing, and retrace specific verses with `mesh`.
2. **Word-level KJV alignment.** Verse-level is exact; word-level is not. A forced alignment or a KJV-with-Strong's dataset would close this.
3. **Full versification crosswalk.** LXX Psalms are offset; other LXX books, Vulgate, and Hebrew titles need a proper mapping.
4. **More commentary.** Matthew Henry, JFB, Clarke, and Patristics are public domain and high-value. Sefaria covers Jewish commentary on demand.
5. **Syntax/clause layer.** The chunks are verse-level. A Hebrew/Greek clause parser or treebank would unlock discourse and syntax channels.
6. **Semantic search.** FTS is exact; embeddings would help thematic retrieval. Keep embeddings as an augmentation, not a replacement for explicit links or the verse mesh.
7. **Study scanner depth.** The thread scanner treats `##` as the chunk boundary and extracts explicit citations. It does not parse nested `###` chunks, resolve allusions, or watch files. User notebooks use the same scanner and are re-indexed on `remember`. If study use grows, add section-level display and a deliberate re-scan workflow before adding automation.
8. **Apparatus depth.** STEPBible variants are a working apparatus, not a full BHS/NA28 apparatus.
9. **ANE / archaeology / GIS.** Book context and SAHD are placeholders; this is a large external-data project.
10. **Evaluation.** Build golden questions and measure retrieval recall, citation accuracy, and hallucination rate before calling it reliable.
11. **UI.** CLI/API/MCP exist; a reading/study UI does not.
12. **License review + packaging.** Especially LXX (NC) and SDBH (SA).
13. **Regression coverage and operations.** Sefirot threads, user identity/notebook scoping, MCP protocol shape, backup/restore, and core parsing have tests. The other channels need tests; add a backup scheduler and a schema version before calling the database operationally safe.
14. **Real accounts for Ritual.** The current local user table is identity metadata, not authentication. When the Ritual site gets accounts, authenticate there (passkeys/OAuth/session cookies), then pass the authenticated user id to Levi server-side. Keep the browser and the model outside the identity trust boundary.

---

## 11. Rebuild and verify

```bash
cd /home/damian/Documents/ENGRAM1/Dirac-Sea/Levi-s-Soul

# Full rebuild (all bundled sources)
bin/levi build --reset

# Targeted rebuilds
bin/levi build --only translations,stepbible
bin/levi build --only lexicons,enrich_words
bin/levi build --only crossrefs,lxx,topics
bin/levi build --only commentary,language,purpose,chunks
bin/levi build --only places,characters,overlap,ancient_versions,cognates
bin/levi build --only variants,audit,sefirot,fts

# Verify
bin/levi doctor
bin/levi overview
bin/levi whoami
bin/levi user show
bin/levi stats
bin/levi verse "John 3:16"
bin/levi interlinear "Genesis 1:1"
bin/levi lang "Daniel 2:4"
bin/levi purpose "Ezekiel 27"
bin/levi sefaria "Genesis 1:1" --rashi
bin/levi sefirot scan
bin/levi sefirot threads
bin/levi sefirot mesh "John 6:35"
bin/levi sefirot review
python3 -m unittest discover -s tests -v   # 45 tests
```

If you change the schema, run:

```bash
python3 -c "from levi_engine import db; db.init()"
```

`db.init()` creates new tables with `IF NOT EXISTS`; it does not migrate old columns.

---

## 12. One-sentence summary

Levi is back: a 607.5 MB SQLite Bible-study engine with 31,102 verses, 447k original-language tokens, 9 translations, LXX/Vulgate/Peshitta/Targums, 256k cross-references, 373k topic links, language-switch and language-purpose tagging, a labeled Greek→Aramaic bridge, commentary, FTS, a Sefirot study-memory graph with 9 study threads, 76 sections, a 512-row verse-memory index, a local JSON user table with an indexed personal notebook, and CLI/HTTP/MCP front doors — broad enough to be genuinely useful, uneven enough that the status labels matter.


---

## 13. Semantic + graph layer (2026-11-27)

The VDB build is live as Levi's semantic layer:

- `/semantic` — originals-only word+lemma embedding index (bge-m3 fp32):
  71,929 vectors, **100% of them voting** through graph membership
  (word -> contains -> verse; lemma -> instance_of -> words -> verses),
  IDF-weighted verse aggregation. Responds `"index": "originals-words-graph"`.
- `/graph_neighbors` — the 3D spectral chapter graph: associationally close
  chapters cluster together; it is the layout behind the Ritual brain viz.
- Ritual gating: `semantic_search` + `/semantic` are available on EVERY
  route (free + pro) — embed cost is negligible and the relay rate limit
  bounds abuse. `graph_neighbors` is likewise always available. The relay
  still tells Levi his route per request (COMPUTE ROUTE note).
- The brain viz draws a static `graph3d.json` background (31,102 verses,
  1,189 chapters, 241k verse edges, spectral-embedded) and live pulses from
  the relay SSE — semantic hits glow warm, graph hits cold, on the DOM flare.

## 14. Interpreter pivot — the machine reads The Word (2026-12-02)

### Posture — from evidence-surface to interpreter
We are building an **interpreter**, not a reference system. Humans misread
because they read fragments and import tradition. Levi's edge is that it
reads the whole canon and is bound to derive every reading from the original
alone. The product is a **reading (a verdict)**, justified only by the
original-language chain that produces it.

### Authority ladder — authoritative order, `#ref LADDER-T1..T5`
- **`#ref T1` Same author / same book.** John interprets John before anyone else.
- **`#ref T2` Canon-internal usage.** Scripture interprets Scripture.
- **`#ref T3` Original word + grammar in its clause.** The inflections ARE the
  grammar (Hebrew / Aramaic / Greek).
- **`#ref T4` Contemporaneous cultural context.** Covenant, cult/temple,
  kingship, kingdom-imperial idiom, purity, second-temple usage. The only
  outside allowed — allowed because the text does not make sense without it.
- **`#ref T5` LXX.** Earliest translation-interpretation; subordinate to its
  Hebrew parent.

Everything later (fathers, commentary, modern translations, confessional
systems) is **weight zero** — not "weigh less", *dead as authority*. The
ladder mechanically demotes anything non-original.

### Sources die except the original — `#ref SOURCES-DIE`
Sources exist only to recover context (T4) and to reconstruct the original
text (TEXT-COMPILE). Each is a **build-time input; then it dissolves**.
Runtime knows only T1–T5.

### Earliest-text compile — missing artifact, new deliverable — `#ref TEXT-COMPILE`
There is **no unified, free, machine-readable "oldest manuscript" text
spanning OT + NT together**. It has not been done: OT and NT live in separate
ecosystems, separate epochs (oldest complete Hebrew = Leningrad 1008; oldest
NT = 3rd–4th c.), separate licenses — and "the original text" is a critical
reconstruction (editor choice), not a manuscript. We rebuild it once,
at build time, from:
- **Hebrew:** WLC 1008 (Public Domain) base; Aleppo Codex (CC-BY) cross-check;
  DSS + Samaritan Pentateuch + Targum as older witnesses (CACCHT, CC BY-NC) —
  apparatus only.
- **Greek:** Codex Sinaiticus XML (downloadable) + CNTR early-witness
  transcriptions (< AD 400) + Bunning Heuristic Prototype; SBLGNT with license
  care for commercial repackaging; **NA28 avoided** (restricted).
- **Reconstruct:** at each variant unit, prefer the earliest-attested reading.
Then the witnesses die; only the reconstructed original + T4 context remains.

### What we run on today — `#ref CURRENT-TEXT`
STEPBible Greek (Byzantine-tradition base, KJV-aligned, OpenText-style
morphology) + STEPBible Hebrew (Leningrad/WLC lineage, ketiv/qere) + LXX
(Rahlfs 1935) + curated Aramaic roots/Peshitta + MACULA alignments.
This is a **modern-tagged approximation, not an earliest reconstruction**.
TEXT-COMPILE replaces it.

### Punctuation is dead — `#ref NO-PUNCT`
The earliest manuscripts carry no punctuation, spacing, or verse marks;
punctuation is a later editorial layer. Structure is derived from **morphology
+ word order (T3) only**. "Punctuation variants" are late guesses and are
dropped from the stack entirely. Where the original permits two grammatical
parses, the interpreter says so from the inflections alone, and T1 (the
author's own usage) decides where it can.

### Canon-in-context is retrieval, not giant context — `#ref RETRIEVAL`
No public model holds the whole canon in one context window reliably, and
attention degrades over long contexts. **Quality over quantity**: the
cross-ref / pericope / verse-neighbor graph is the "read the whole"
mechanism — not a single enormous prompt. The cross-reference upgrade stays
first-class (it is what serves T2).

### Context is taught once — deferred for compute — `#ref CONTEXT-DEFER`
Baking T4 into weights requires training compute we do not have now. Until
then T4 is a **retrieval lookup (contemporaneous sources)**, never an
authority. The goal stands: context taught once, then the source dies.

### Verdict-first protocol — `#ref VERDICT-FIRST`
The API's posture flips: state the reading first; justify it with only the
T1–T4 chain. The original-language evidence survives because it *is* the
original — not because it is a "source."

### Guardrail — `#ref AUDIT PROMPT`
No reading stands unless it can be shown **derivable from T1–T4**.
Automated interpretation's fatal failure is silently re-importing the dead
sources from model training, dressed as derivation. An audit prompt runs
behind every interpretation and rejects any conclusion whose T1–T4 chain does
not close. This is the integrity clause keeping Levi a reader of The Word and
not a new tradition wearing authority.
