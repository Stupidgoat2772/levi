# Matzav — Levi Monster, current situation

*Matzav* (מצב) means “situation” or “state.” This is an honest snapshot of what Levi is, what works, and what is still missing. Generated on 2026-10-25 from `docs/Levi-Channels.json` and the current database.

## The short version

Levi is a local, SQLite-based Bible-study engine. It keeps the text, original languages, ancient witnesses, language setting, cross-references, commentary, and Levi’s own study memory separate instead of flattening them into one answer.

- **97 channels** are mapped: **42 implemented**, **38 partial**, **1 on-demand**, and **16 ideal-only**.
- **31,102 verses** with **447,368 original-language tokens**, **280,262 translation rows**, **256,649 cross-references**, **15,046 commentary entries**, and **52,676 ancient-version rows**.
- **Sefirot** is the study-memory channel: **9 study threads**, **76 sections**, **512 indexed reference occurrences**, **93 active entries**, and **16 personal links** in the current build. Eight starter notes are marked `source=seed`; the generated Markdown corpus lives in `data/studies/`, and **1 user notebook(s)** are indexed from `data/users/` with `user_id` scoping.
- **Local identity** uses **1 registered user(s)** in `data/users.json`; the default is **damian**. `bin/levi whoami` and the MCP initialize instructions name the current user. No password, API key, or session token is stored in the registry or sent to a model.
- The database is about **607.5 MB** and is **not** in git. `bin/levi backup` makes a checked snapshot in `data/backups/`.

### What is strong

- The verse ID spine is consistent and joins translations, tokens, ancient versions, commentary, and notes.
- The original-language layer is real, not a gloss-only shortcut: token order, Strong’s codes, morphology, lemmas, and lexicons are stored.
- The system distinguishes manuscript, reconstruction, translation, commentary, and personal note with labels and confidence values.
- CLI, MCP, and HTTP all use the same query layer, so an agent and a person see the same evidence.
- The default study page is quiet: it shows glosses and the shape of the passage first, and reserves full lexical detail for `--full`.
- Sefirot now supports a notebook entry that references personal cross-references (Layer 2) and other notebook entries (Layer 1).
- Sefirot is verse-first: the verse is the key, and `mesh` brings its text, every notebook memory anchored to it, and ranked Bible cross-references into one traceable view.
- A JSON user table defaults to Damian, and each user has a Markdown notebook that is indexed into Sefirot. Identity is resolved server-side; no key is put in the model context.
- The user scope is additive: personal notebooks and notes are filtered by `user_id`, while shared studies and seed notes remain visible to everyone.
- Backup, restore, SQLite integrity checking, and Sefirot FTS/reference-index synchronization checks are built in.

### What is weak

- Breadth is uneven. Some channels are deep; others are small seeds or just placeholders.
- Word alignment between English and the original languages is approximate at the word level.
- There is no syntax tree, full critical apparatus, full LXX/Vulgate crosswalk, or semantic vector search.
- Commentary coverage is public-domain and uneven. Modern critical scholarship is absent for licensing and cost reasons.
- The Sefirot graph is only as useful as the notes and studies Levi actually writes. Eight seed notes plus generated studies are not a knowledge base.
- Study-thread scanning is a manual sync. Reference extraction is conservative, so unusual citations can be missed; `###` headings stay inside their `##` section rather than becoming separate chunks.
- Local identity is ambient resolution, not authentication. There are no authenticated accounts, per-user permissions, or encrypted notebooks yet.
- There is no authentication on the HTTP API, no backup scheduler, and no complete regression suite.

## Words used here

- **Verse ID** — the one stable name for a verse, such as `John.1.1`. Every table joins on it.
- **Token** — one word as it appears in the Hebrew, Aramaic, or Greek text. A token is not the same as an English word.
- **Strong’s number** — a standard dictionary number for a biblical word (for example, H7307). It is a pointer, not a full definition.
- **Lemma** — the dictionary form of a word, the form you would look up.
- **Morphology** — the grammar labels for a word: tense, person, number, gender, and so on.
- **FTS** — full-text search. Levi uses SQLite FTS5 to find exact words and phrases. It does not understand ideas the way a person does.
- **Sefirot** — the name of Levi’s study-memory channel. Here it means layered study, not a Kabbalistic claim.
- **Sefirot graph** — a relational web that is computed from similarity signals, not from document titles. Today the signal is an explicit shared scripture reference plus the public Bible cross-reference table. The same graph can later add chunks, semantic similarity, and other user content as new edge types.
- **User table** — the JSON file `data/users.json`. It maps a stable user id to a display name, aliases, notebook path, role, and active flag. It is identity metadata, not an authentication database.
- **User notebook** — one Markdown file per user under `data/users/`. It holds personal context and the study history the user and Levi walked through together. Its `##` sections and explicit scripture references are indexed into Sefirot.
- **Identity resolution** — the backend chooses the current user from a trusted explicit id, `LEVI_USER`, the OS account name, or the registry default. No password or key is involved. `whoami` shows the result.
- **Layer 1** — a notebook entry: something Levi wrote and anchored to scripture.
- **Study thread** — one Markdown study session. Its first real `#` heading is the thread name; each `##` heading is a section.
- **Section / chunk** — one `##` heading and the prose beneath it. A `###` heading stays inside that chunk.
- **Verse mesh** — a verse-centered graph. It joins the verse text, notebook memories anchored or linked to that verse, and the Bible cross-reference table. Threads and sections are only labels for where a memory lives.
- **Scan** — the explicit sync that reads Markdown studies, updates the thread/section index, and archives sections or threads whose files disappeared. It is not a watcher.
- **Layer 2** — a personal cross-reference link owned by a Layer 1 note. It points to a verse or to another note.
- **Engram** — a small, linked study memory that can be retraced later.
- **Trace** — follow the links and parent/child notes from one note so the path is visible.
- **Path** — find the shortest visible connection between two notes, following links in either direction.
- **Review** — a small queue of notes that are still seeds, open questions, or missing anchors/links.
- **Backup / restore** — `backup` makes a checked snapshot without stopping the database; `restore` replaces the live database offline after making a safety snapshot.
- **Confidence** — how settled a note is: seed, exploratory, working, or settled. It is a label, not a proof.
- **MCP** — the local stdio server that lets an AI agent call Levi’s tools.
- **HTTP API** — the local web address that lets other programs read Levi and, for Sefirot, add notes and links.

## How to use it

```bash
# First look and local identity
bin/levi overview
bin/levi whoami
bin/levi user show
bin/levi user remember "Damian is studying the bread discourse." \
  --section "Study history" --title "Bread discourse" --ref "John 6:35"

# Core study (quiet by default; add --full for lexicon detail)
bin/levi context "John 1:1"
bin/levi context "John 1:1" --full
bin/levi verse "Romans 8:28" --json
bin/levi search "living water"
bin/levi word H7307

# Sefirot notebook and study threads
bin/levi sefirot scan
bin/levi sefirot threads
bin/levi sefirot mesh "John 6:35"
bin/levi sefirot recall "Logos" --depth 2
bin/levi sefirot recall --ref "John 1:1"
bin/levi sefirot trace logos-creation-and-incarnation --depth 3
bin/levi sefirot path logos-creation-and-incarnation tyre-and-babylon-trade-lament
bin/levi sefirot review
bin/levi sefirot add --title "My note" --body "What I saw" --ref "John 1:1" --tag john
bin/levi sefirot link 1 --to-ref "Genesis 1:1" --relation echo
bin/levi sefirot link 1 --to-node 2 --relation theme
bin/levi sefirot unlink 17
bin/levi sefirot export --format md > notebook.md

# Maintenance
bin/levi doctor
bin/levi backup
# Restore is offline and asks for confirmation:
# bin/levi restore data/backups/levi-YYYYmmdd-HHMMSS.db --yes
bin/levi build --only sefirot
python3 -m unittest discover -s tests -v
```

MCP: add `bin/levi mcp` as a stdio MCP server. It advertises agent instructions and two prompts (`study_passage`, `recall_notebook`) in addition to its tools. HTTP: `bin/levi serve --port 8777`. Both expose the same channels; the server is unauthenticated and local-only by default.

## Modules

| Module | Role | What it does | Main shortcoming |
|---|---|---|---|
| `bin/levi` | Launcher | Runs `python3 -m levi_engine.cli` from any directory. It sets PYTHONPATH to the repo. | Not pip-installable; it depends on the repo layout. The database is found by path, not by a service. |
| `levi_engine/config.py` | Canon, references, curated context | Canonical book list, reference parser, book context, mixed-language events, purpose overrides, Aramaic bridge, source registry, the default study folder (`data/studies`, with a `studies/` fallback), and the user registry/notebook paths. | Book dates and genres are traditional/approximate. Language purpose is heuristic. The Aramaic bridge is a labeled reconstruction, not a manuscript. |
| `levi_engine/db.py` | SQLite schema, stats, backup/restore | Creates all tables, FTS5 indexes, connection settings, and row counts. The Sefirot tables live here, including study threads, sections, the verse-memory index, and the additive `user_id` scope. `backup` uses the SQLite online backup API plus `quick_check`; `restore` is offline, asks for confirmation at the CLI, snapshots the current database first, and verifies the restored copy. | Schema changes are additive `CREATE IF NOT EXISTS` plus a few `ALTER TABLE` checks; there is no numbered migration history or checksum. One 607 MB file holds everything. Backups are not scheduled. |
| `levi_engine/ingest.py` | Build pipeline | Rebuilds translations, original-language tokens, lexicons, cross-references, LXX, topics, commentary, language tags, purpose, place/character data, ancient versions, chunks, variants, Sefirot, and FTS. The Sefirot step scans the Markdown study folder and every registered user notebook. | The source folders must already exist. Downloads are not automated inside the build. Several steps delete and rebuild their whole table. |
| `levi_engine/query.py` | Read/query layer | Verse, chapter, interlinear, word, search, cross-reference, topic, commentary, language, context, overview, notes, doctor, and user-scoped Sefirot hooks. The default context page is quiet; `full=True` adds lexicon detail and more commentary. | Token lookups can be N+1 queries. Search is lexical FTS5, not semantic. The full context bundle can still be large. |
| `levi_engine/sefirot.py` | Study notebook and verse graph | Layer 1 notes, Layer 2 personal links, Markdown study threads (`##` sections), registered user notebooks, automatic scripture-reference extraction, a verse-first mesh (verse text + anchored notebook memories + ranked Bible cross-references), recall, trace, show, path, review, unlink, list, stats, Markdown/Mermaid export, and starter seed notes. Personal notes and notebooks are filtered by `user_id` while shared studies and seed notes remain visible. | The scanner is an explicit sync, not a watcher. Reference extraction is conservative and can miss unusual citations. The mesh follows explicit Bible cross-references plus notebook anchors and personal links; it does not understand meaning or match section titles. Paths are bounded. The eight seed notes and the generated studies are examples, not settled scholarship. There is no visual graph editor yet. |
| `levi_engine/users.py` | Local identity and personal notebooks | Loads and validates the JSON user table, resolves identity from a trusted explicit id, `LEVI_USER`, the OS account, or the registry default, and manages Markdown notebooks. It appends dated `###` entries, keeps them inside their `##` section, and re-indexes the notebook into Sefirot. No password or API key is read. | This is not an authentication system. The HTTP trusted header is opt-in and must be set by an authenticated local proxy. Multi-user authorization, passkeys/OAuth, and the Ritual website's accounts remain future work. |
| `levi_engine/cli.py` | Command line | Human-study and debugging front door, including `overview`, `context --full`, `whoami`, `user show/remember/scan`, `sefirot scan/threads/mesh`, `sefirot path/review/unlink`, `doctor`, `backup`, and `restore`. | Output is tuned for a terminal. Large graphs need `--json`. There is no paging. Restore is deliberately offline and CLI-only. |
| `levi_engine/mcp.py` | MCP stdio server | 37 tools over newline-delimited JSON-RPC, plus initialize instructions that name the current user and `study_passage` / `recall_notebook` prompts that teach an agent the layer order. User tools are `levi_whoami`, `levi_user_notebook`, and `levi_user_remember`; Sefirot tools are user-scoped. | No authentication because it is a local stdio process. The client must handle large JSON tool results. Restore is not exposed as a tool. |
| `levi_engine/api.py` | HTTP JSON API | GET endpoints for every read channel plus `/whoami`, `/users`, `/user/notebook`, `/overview`, `/doctor`, `/sefirot/path`, `/sefirot/review`, `/sefirot/threads`, and `/sefirot/mesh`; POST endpoints for `/user/remember` and Sefirot add/link/update/unlink/archive/scan. The API resolves the user server-side. | Unauthenticated and bound to localhost by default. The optional `X-Levi-User` header works only with `LEVI_TRUST_USER_HEADER=1` and an authenticated proxy. Do not expose it publicly without a reverse proxy and auth. |
| `levi_engine/sefaria.py` | On-demand Sefaria bridge | Fetches and caches Rashi, Ibn Ezra, Ramban, and Targum text one reference at a time. | Requires network on first use. Text licenses vary by source. Cached rows can become stale. |
| `scripts/build_channel_registry.py` | Channel registry generator | Writes `~/Levi-Channels.json` and `docs/Levi-Channels.json` with every ideal/current channel and its status. | The registry is broader than the implementation. A channel marked implemented still needs its own source and quality caveats. |
| `scripts/build_matzav.py` | This document's generator | Writes `Matzav.md`, `docs/Matzav.md`, and `~/Matzav.md` from the registry plus the notes here. | Manual module notes can drift if the code changes; rerun it after structural changes. |
| `tests/` | Regression tests | 45 tests: Sefirot seed/recall/link/trace/path/review/unlink/export/validation/context/doctor, study-thread parsing/scan/mesh/archive/export/idempotent re-scan/default folder, verse mesh crossrefs/notebook memory, user identity precedence and no-secret output, user-notebook append/re-index/scoping, user-created note scoping, trusted-header opt-in and rejection, schema migration for old databases, MCP initialize/tools/prompts, CLI parser, backup/restore, references, schema, notes, and API thread/mesh/scan/whoami/remember routes. | Only Sefirot, the user registry/notebook, the study-thread scanner, MCP protocol shape, and the core parser/schema/backup path are covered. There is no full regression suite for the other channels yet. |
| `data/db/levi.db` | Primary database | 31,102 verses, 447,368 original-language tokens, 280,262 translation rows, 256,649 cross-references, and the Sefirot graph: seed notes, shared study threads, sections, user-scoped notebooks/notes, personal links, and the verse memory index. | Untracked by git. Use `bin/levi backup`; it writes a checked snapshot to `data/backups/`. Rebuilding needs all source corpora present. |
| `data/studies/` | Study source corpus | Eight Markdown study sessions. One file is one thread; each `##` heading is a section. Generated studies may begin with a bracketed tag heading and a metadata blockquote. | The files are the source of truth; the database is the searchable index. Run `bin/levi sefirot scan` after editing. `README.md` is skipped. The scanner recognizes explicit citations only. |
| `data/users.json` | User table | A small JSON registry of local users: id, display name, aliases, notebook path, role, and active flag. It defaults to Damian and contains no passwords, API keys, or session tokens. | It is identity metadata, not authentication. Editing it can change which notebook is attached to an ambient identity; keep the default user present. |
| `data/users/` | Personal notebooks | One Markdown notebook per user. Each `##` section is a memory chunk; `###` entries are dated study-history or personal-context notes. Explicit scripture references are indexed into Sefirot and scoped by `user_id`. | The template contains only placeholders until the user confirms details. The notebook is personal context, not doctrine or a public profile. It is not encrypted at rest. |
| `data/src/` | Source corpora | Scrollmapper translations, STEPBible, LXX, OpenBible cross-references, commentary, Aramaic Root Atlas, and related source files. | Licenses differ. Some corpora are large and are not in version control. Missing files silently skip parts of the build. |
| `docs/Levi-SITREP.md` | System specification | The broad philosophy: text first, language layers, ancient witnesses, context, interpretation, and uncertainty. | It is a design/status document, not a build log. Use Matzav for the current snapshot. |
| `docs/Levi-Channels.json` | Machine-readable channel map | Every channel with status, maturity, sources, storage, access, dependencies, and notes. | Ideal-only channels are intentionally included. Do not read the presence of a channel as proof that its data is complete. |

## Users and identity

`data/users.json` is a small JSON table of local users, not an authentication database. It defaults to **Damian** and contains identity metadata only: id, display name, aliases, notebook path, role, and active flag. There are no passwords, API keys, or session tokens in it.

The backend resolves the current user without asking the model:

1. a trusted explicit id supplied server-side (the HTTP API only accepts its optional header when `LEVI_TRUST_USER_HEADER=1`, behind an authenticated proxy);
2. `LEVI_USER` or `LEVI_USER_ID`;
3. the operating-system account name;
4. the registry's `default_user` (Damian).

An unknown explicit id is rejected. An unknown environment value falls back to the default with a warning unless `LEVI_USER_STRICT=1`. `bin/levi whoami` and the MCP tool `levi_whoami` show the result; the MCP initialize instructions name the current user at session start. The identity is then used as a `user_id` scope inside Sefirot. The model never receives a key and never chooses an identity by itself.

Identity options considered:

- **Ambient local identity (chosen).** The OS account or `LEVI_USER` names the user. No secret is stored, typed, or sent to the model. This is the right default for a single-person local tool.
- **Trusted gateway header (future web).** An authenticated local proxy or Ritual server validates the account and passes the user id server-side. The browser never sets it directly; `LEVI_TRUST_USER_HEADER=1` is only safe behind that gateway.
- **Unix socket peer credentials.** A local daemon can read `SO_PEERCRED` and use the OS uid, avoiding a header entirely. This is a stronger local-only option if Levi becomes a service.
- **OS keyring or a per-install token.** A keyring entry can prove a persistent local session without placing the secret in a prompt. The model sees only the resolved identity, never the key.
- **Passkeys / WebAuthn or OAuth for Ritual accounts (future).** The website authenticates its own accounts, then passes the authenticated user id to Levi on the server side. This is the intended multi-user path.
- **mTLS client certificates.** Useful for machine-to-machine clients, but too heavy for a local CLI.

What not to do: compare a password or shared key pasted into chat, let a browser set `X-Levi-User` directly, or let the LLM choose an identity. Those all cross the trust boundary in the wrong direction.

Each user may have one Markdown notebook under `data/users/`. It is ordinary study Markdown: `##` sections are memory chunks, `###` entries stay inside their parent section, and explicit scripture references are indexed. The notebook is for personal context and for the study threads the user and Levi walked through together. It is not doctrine and not a public profile. Levi writes only what the user confirms, using `levi user remember` or `levi_user_remember`.

This is deliberately not authentication. There are no dedicated accounts, passkeys, OAuth, permissions, or encrypted notebooks yet. Those belong to the future Ritual website, which should authenticate its own accounts and pass the authenticated user id to Levi server-side. A browser or an LLM must never be allowed to choose its own user id.

## Sefirot — the study notebook channel

Sefirot is a study memory with two layers. It is deliberately separate from the simple `notes` table. A simple note is an annotation. A Sefirot entry is an engram: an anchored thought that can be linked and retraced. The signal is the verse reference. Study threads and `##` sections are containers for search and organization; their names are not matching keys.

More fundamentally, Sefirot is a **relational network computed from similarity**, not a folder of titled documents. The system automatically connects information that shares a real signal. For now the signal is an explicit scripture reference: memories anchored to the same verse are drawn together, and the public `cross_refs` table links neighboring verses. The same graph is designed to accept other edge types later: passage chunks, semantic/embedding similarity, and user content. Every edge should remain inspectable and retraceable; an automatically suggested connection is not the same thing as a settled claim.

### Study threads — one file, one session

A study thread lives in one Markdown file under `data/studies/` (override with `LEVI_STUDIES_DIR`). The first real `#` heading names the thread. Older generated studies may begin with a tag line such as `# [bible, levi, tech]`; that line becomes tags, and the next `#` heading becomes the thread name. Each `##` heading opens a section. A `###` heading stays inside the section above it.

```markdown
# Bread of Life study

A short opening thought. It can cite John 6:35.

## Bread in the wilderness

Exodus 16:4 is the key text.

## John 6 discourse

Jesus says John 6:35, 48, 51.
```

`bin/levi sefirot scan` is an explicit sync, not a file watcher. It creates or updates the thread and its sections, extracts scripture references, and archives sections or threads whose source disappeared. The Markdown files remain the source of truth; the database is the searchable index. `README.md` files and files or folders beginning with `_` are skipped.

### The verse mesh — verse, memory, and cross-reference

Every explicit reference in a thread or section is mapped to a verse through `sefirot_ref_index`. `bin/levi sefirot mesh "John 6:35" --depth 1` starts at that verse and returns:

1. the verse text;
2. every notebook memory anchored or personally linked to the verse, whether it is a study section or a manual note;
3. ranked Bible cross-references from the `cross_refs` table, with the verse text and memories at each target;
4. a set of `edges` so the agent can walk from verse to verse instead of guessing from titles.

The section/thread name is only a label for where a memory lives. Two studies that cite the same verse are not matched by title; they both appear because they are anchored to the same verse. `other_refs` is nearby context inside one memory, not a second matching key.

- The verse is the signal. Sections and threads are storage and search organization.
- The mesh follows the Bible's cross-reference table plus the notebook's explicit verse anchors and personal links. It does not use embeddings, section-name similarity, or topic guessing.
- A chapter citation such as `Genesis 3` matches a request for `Genesis 3:19`; this is deliberately broad and is reported as a chapter-level anchor, not as a claim that the exact verse was quoted.
- Extraction is conservative. It recognizes explicit book-and-chapter citations, common abbreviations, ranges, and short lists such as `John 6:35, 48, 51`. It will miss unusual citations and it is not semantic search.
- `--depth 0` shows only the starting verse. `--depth 1` follows one ring of cross-references; the maximum is 3.
- The `verses` array is the primary result. `occurrences` and `threads` are retained as a compatibility view of the old section index; they are not the matching signal.

### Layer 1 — the notebook

`sefirot_nodes` stores Levi’s own entries. Each one has a title, body, kind, scripture anchors, tags, confidence, provenance, and an optional parent note. Study threads use `kind=study`; their `##` chunks use `kind=section` and point to the thread through `parent_id`. Manual notebook entries keep their own kinds. The body is Levi’s working thought, not a claim that the note is official scholarship.

### Layer 2 — personal cross-references

`sefirot_links` stores typed, weighted links owned by a Layer 1 note. A link points to **one** of two things:

- `to_ref`: a Bible verse or chapter, such as `John.1.1`.
- `to_node`: another Layer 1 notebook entry.

So a notebook entry references Layer 2, and it can also reference Layer 1. That is the clarification that shaped this design. The link types include `see-also`, `echo`, `contrast`, `theme`, `fulfills`, `supports`, `depends`, `corrects`, `question`, `language-evidence`, `method`, and `anchor`.

### Recall, trace, path, and review

- `recall` searches titles, bodies, refs, and tags with FTS5. It can also start from a Bible reference, including notes personally linked to that verse. It then walks outward through links and child notes. Sections carry their study thread in the result.
- `mesh` is the verse-first trace: verse text → anchored memories → Bible cross-references → memories at neighboring verses. Sections are labels, not matches.
- `trace` starts at one note and follows the graph in a bounded, cycle-safe walk. It returns notes, edges, paths, and the scripture leaves at the end of the branches.
- `path` finds the shortest visible connection between two notes. It follows links in both directions and includes parent/child edges, so the answer can be retraced rather than guessed.
- `review` returns a small queue of notes that are still seeds, open questions, missing anchors, or have no personal links. It is a prompt for study, not a grade.
- `unlink` removes one personal cross-reference by its link id; `show` prints those ids.
- Each result keeps a `paths` list so the user can see how it was reached, not just what matched.

### Commands and tools

| Surface | Access |
|---|---|
| CLI | `bin/levi whoami`, `bin/levi user list|show|remember|scan`; `bin/levi sefirot scan|threads|studies|mesh|key|recall|trace|path|review|show|add|link|unlink|update|archive|list|stats|seed|export` |
| MCP | `levi_whoami`, `levi_user_notebook`, `levi_user_remember`; `levi_sefirot_scan`, `levi_sefirot_threads`, `levi_sefirot_mesh`, `levi_sefirot_recall`, `levi_sefirot_trace`, `levi_sefirot_path`, `levi_sefirot_review`, `levi_sefirot_show`, `levi_sefirot_add`, `levi_sefirot_link`, `levi_sefirot_unlink`, `levi_sefirot_list`, `levi_sefirot_stats` |
| HTTP | `GET /whoami`, `/users`, `/user/notebook`, `/sefirot/threads`, `/mesh`, `/recall`, `/trace`, `/path`, `/review`, `/show`, `/list`, `/stats`, `/export`; `POST /user/remember`, `/sefirot/scan`, `/add`, `/link`, `/unlink`, `/update`, `/archive` |

### What the starter notes are

The eight starter notes cover a layered reading method, how the notebook works, the Logos/creation connection, Genesis order-from-chaos, Daniel’s Hebrew-to-Aramaic switch, the retained Aramaic in Mark 5:41, shepherd language from Psalm 23 to John 10, and the Tyre/Babylon trade-lament echo. They are marked `source=seed` and `meta.seed=true`. They are examples to edit, archive, or replace.

### What the study corpus is

`data/studies/` currently holds eight generated Markdown studies: Bread, Faith and Work, Flesh and Spirit, Magic/Faith/Wisdom, Power and Love, Reward/ROI, Technology and the Veil, and Travail/Wisdom/Blessing. They are scanned as shared study threads (`source=markdown`, `user_id=NULL`), not as seed notes. They are useful examples of the format and of cross-study reference links, not a settled commentary set. Registered user notebooks are scanned as `source=user` threads and scoped by `user_id`.

### What Sefirot is not

- It is not a Kabbalistic claim; the name is a memory metaphor for layered study.
- It is not a replacement for the public cross-reference channel. OpenBible links are shared evidence; Sefirot links are Levi’s personal, curated connections.
- It is not semantic search yet. It is exact FTS, explicit links, and explicit citations. A future embedding layer can add semantic edges, but it must not replace the traceable links or turn a similarity score into a proof.
- The study scanner is not a watcher and not an editor. It reads Markdown; it never rewrites Levi’s files.
- The mesh is not a claim that every citation is a proof text. It is a verse-anchored memory index plus a ranked cross-reference trail. A section or thread title never decides relevance.

## Channel map

### Counts

| Status | Channels |
|---|---:|
| implemented | 42 |
| partial | 38 |
| on-demand | 1 |
| ideal-only | 16 |
| **Total** | **97** |

### By group

| Group | Channels | Implemented | Partial | On-demand | Ideal-only |
|---|---:|---:|---:|---:|---:|
| Text, canon, original languages | 18 | 12 | 5 | 0 | 1 |
| Language, words, lexicon | 23 | 14 | 8 | 0 | 1 |
| Syntax and discourse | 9 | 1 | 5 | 0 | 3 |
| Cross-reference and topical | 8 | 3 | 5 | 0 | 0 |
| History, culture, background | 8 | 1 | 5 | 0 | 2 |
| Interpretation and reception | 10 | 1 | 5 | 1 | 3 |
| Search, agent, infrastructure | 21 | 10 | 5 | 0 | 6 |

### Text, canon, original languages

The spine: verse IDs, translations, Hebrew/Greek, LXX, Vulgate, Peshitta, Targums, apparatus, alignment, chunks.

| ID | Channel | Status | Maturity | What it does | Storage and access | Pitfalls / notes |
|---|---|---|---:|---|---|---|
| `canonical_verse_spine` | Canonical verse spine | implemented | 5 | One ID per verse using full book names, e.g. Genesis.1.1 and 1Corinthians.13.4, with testament, book order, chapter, verse, and book context. | verses<br>cli, mcp, http | This is the join key for the whole system. _(confidence: high)_ |
| `kjv_text` | KJV verse text | implemented | 5 | The 1769 King James text for all 31,102 verses, used as the default English reading and search surface. | verses.kjv_text, translations<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `translation_compare` | Public-domain translation rack | implemented | 5 | Nine English/Latin translations side by side: KJV, ASV, NHEB, YLT, Darby, BBE, Webster, Geneva 1599, and Vulgate. | translations<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `hebrew_masoretic_text` | Hebrew Masoretic text | implemented | 5 | TAHOT Hebrew/Aramaic tokens with niqqud, cantillation, transliteration, Strong's codes, morphology, and glosses. Psalm titles are folded onto verse 1 as negative-position tokens. | verses.hebrew, words<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `greek_nt_text` | Greek New Testament text | implemented | 5 | TAGNT Greek tokens with transliteration, Strong's codes, morphology, glosses, and edition attestation columns from the STEPBible data. | verses.greek, words<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `critical_texts` | Critical-text witnesses | partial | 2 | TAGNT carries edition/attestation columns used by NA28/NA27, SBLGNT, WH, Tregelles, TR, and Byzantine traditions, but the full running texts are not all stored as separate channels. | words (edition metadata), source_registry<br>cli, mcp | Next step: store each edition as a parallel text or per-token witness set. _(confidence: medium)_ |
| `textual_apparatus` | Textual / spelling apparatus | partial | 3 | 13,236 STEPBible variant records: Ketiv/Qere, meaning variants, spelling variants, and manuscript annotations. This is a working apparatus, not a full BHS/NA28 apparatus. | variants<br>cli, mcp, http | Variant records retain the source label and token position. _(confidence: medium)_ |
| `septuagint` | Septuagint (Rahlfs 1935) | implemented | 4 | Rahlfs Greek Old Testament aligned to canonical verses, with a Psalm-numbering offset and a versification warning. License is CC BY-NC-SA 4.0. | lxx_verses, lxx_books<br>cli, mcp, http | Non-Psalms books may still have local versification differences. _(confidence: medium)_ |
| `vulgate` | Latin Vulgate | implemented | 4 | Latin Vulgate text loaded as a translation in the parallel rack. | translations<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `peshitta` | Peshitta (Syriac) | implemented | 4 | Peshitta OT and NT verse text (30,512 verses) aligned to canonical IDs from the Aramaic Root Atlas corpus. | ancient_versions<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `targums` | Targums (Aramaic) | implemented | 4 | Targum Onkelos (Torah), Targum Jonathan (Prophets), and Targum Writings (22,164 verses) aligned to canonical IDs. | ancient_versions<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `ancient_versions` | Ancient-version rack | implemented | 4 | A single query surface for Peshitta and Targum readings, alongside LXX and Vulgate in their own channels. | ancient_versions, lxx_verses, translations<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `manuscript_facsimiles` | Manuscript facsimiles / image index | ideal-only | 0 | Links to digitized manuscripts, plates, and scribal images with shelfmark, date, provenance, and transcription status. | —<br>none | Requires museum/archive partnerships or public IIIF manifests. _(confidence: none)_ |
| `versification_mapping` | Versification mapping | partial | 2 | English/NRSV-style main refs are used for TAHOT alignment; Psalm LXX numbers are offset; Vulgate/LXX/local Hebrew differences are not yet a complete crosswalk. | verses, lxx_verses, chunks<br>cli, mcp | Needed for exact LXX, Vulgate, and Hebrew-title alignment. _(confidence: medium)_ |
| `alignment_layer` | Universal alignment layer | partial | 3 | Verse-level alignment is exact across translations, original tokens, ancient versions, and commentary. Original-language token order is preserved. KJV word-to-original-word alignment is not yet automatic. | verses, words, translations, ancient_versions<br>cli, mcp, http | Next step: forced alignment or manual KJV/Strong's alignment. _(confidence: medium)_ |
| `original_language_chunks` | Original-language chunks (sof pasuq / Greek clause) | implemented | 4 | 31,102 chunk rows. Hebrew/Aramaic verses are tagged sof_pasuq with the Masoretic text; Greek verses are tagged greek_clause with the Greek text. | chunks<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `translation_divergence` | Translation divergence | partial | 2 | Parallel translations make divergence visible, but there is no automated diff, synonym trace, or doctrinal-bias tag yet. | translations<br>cli, mcp | Could add token-level diff and translation-family tags. _(confidence: medium)_ |
| `study_notes_chain` | User notes / annotations | implemented | 3 | Local notes with reference, tag, body, and timestamp; exposed through CLI and MCP. | notes<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |

### Language, words, lexicon

Strong's, lemma, roots, morphology, interlinear, all senses, semantic domains, characters, places, Aramaic bridge, language purpose.

| ID | Channel | Status | Maturity | What it does | Storage and access | Pitfalls / notes |
|---|---|---|---:|---|---|---|
| `strongs` | Strong's numbers | implemented | 5 | Hebrew and Greek Strong's dictionaries plus extended Strong's codes from STEPBible. Every original-language token carries a code where available. | lexicon, words.strongs<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `lemma` | Lemma / dictionary form | implemented | 4 | Greek lemmas come from TAGNT; Hebrew/Aramaic lemmas are enriched from TBESH/TBESG. 447,094 tokens have a lemma. | words.lemma, lexicon.lemma<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `roots` | Roots / root families | partial | 3 | STEPBible root fields and 1,642 Aramaic/Hebrew cognate roots. Hebrew root linking is not complete for every token. | words.root, aramaic_cognates<br>cli, mcp | Next step: normalize root transliterations and link all Hebrew tokens. _(confidence: medium)_ |
| `morphology` | Morphology | implemented | 5 | Hebrew, Aramaic, and Greek morphology codes per token, including tense/aspect, stem, person, number, gender, case, and word type. | words.morph<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `interlinear_gloss` | Interlinear gloss | implemented | 5 | Word-by-word surface, transliteration, Strong's code, morphology, and gloss, ordered by token position. | words<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `lexical_ambiguity` | All possible meanings | implemented | 4 | Lexicon entries preserve the full definitions and sense ranges (TBESH, TBESG, Strong's, SDBH, LSJ). The agent can see multiple senses instead of a single gloss. | lexicon<br>cli, mcp, http | Sense ranking and context selection are not automated yet. _(confidence: medium)_ |
| `semantic_domains` | Semantic domains | implemented | 4 | SDBH semantic-domain links (25,129 rows) for Hebrew and Greek, plus SAHD cultural tags. Domain labels are available per word. | domains<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `louw_nida_framenet` | Louw–Nida / FrameNet / PropBank | ideal-only | 1 | Formal semantic-domain and frame/role annotation beyond SDBH, including frame elements and predicate-argument structure. | —<br>none | Requires licensed Louw–Nida or frame annotation. _(confidence: none)_ |
| `theological_lexicons` | Theological lexicons | partial | 2 | Strong's, TBESH/TBESG, SDBH, and LSJ entries are bundled. TDNT, NIDOTTE, BDB, HALOT, and BDAG are not bundled because of copyright. | lexicon<br>cli, mcp | Public-domain BDB/HALOT alternatives could be added later. _(confidence: medium)_ |
| `collocations` | Collocations / phraseology | partial | 2 | Repeated word forms and phrases can be found through FTS and token queries, but there is no dedicated collocation or idiom index yet. | words, verses_fts<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `figurative_language` | Figurative language / metaphor | partial | 1 | Some figurative senses are visible through lexical definitions, semantic domains, and commentary, but there is no metaphor/idiom tag set. | lexicon, domains, commentary<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `transliteration_pronunciation` | Transliteration / pronunciation | implemented | 4 | STEPBible transliteration for Hebrew, Aramaic, and Greek tokens; useful for spoken-vs-written comparisons, though not a full phonological reconstruction. | words.translit<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `characters` | Characters / prosopography | implemented | 3 | 3,126 TIPNR person entries with name, Strong's code, description, and reference span. The person/place classifier is heuristic. | characters<br>cli, mcp, http | Some group labels and place names remain; refine with manual review. _(confidence: medium)_ |
| `places_gis` | Places / geography | partial | 3 | 3,005 TIPNR place/name entries with descriptions and reference strings. No coordinates, GIS layers, or route reconstruction yet. | places<br>cli, mcp, http | Partial: coverage or automation is incomplete. |
| `aramaic_cognates` | Aramaic cognates | implemented | 4 | 1,642 Hebrew/Aramaic/Arabic cognate roots from the Aramaic Root Atlas, used as a bridge between Semitic word families. | aramaic_cognates<br>cli, mcp | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `koine_aramaic_bridge` | Koine Greek → Galilean Aramaic bridge | partial | 3 | 65 curated Greek Strong's → Aramaic/Jewish-Aramaic equivalents, with transliteration, gloss, confidence, and note. Includes directly retained NT words (talitha, qum, abba, ephphatha, Eloi, lema, sabachthani). | aramaic_bridge<br>cli, mcp, http | This is a labeled proxy, not a manuscript channel. Confidence is high for direct loanwords, medium for semantic equivalents. _(confidence: reconstruction)_ |
| `information_loss` | Information-loss quantifier | partial | 1 | The bridge carries confidence levels and the translation rack exposes divergence, but there is no numeric information-loss score between Greek and Aramaic. | aramaic_bridge, translations<br>cli, mcp | Next step: define loss dimensions (aspect, definiteness, wordplay, honorifics) and score them. _(confidence: low)_ |
| `spoken_written_register` | Spoken vs written register | partial | 1 | Language-purpose labels and Aramaic loanwords provide evidence for speech setting, but there is no dedicated spoken/written classifier. | language_purpose, aramaic_bridge<br>cli, mcp | A research channel, not a verdict. _(confidence: low)_ |
| `language_tags` | Language tags | implemented | 5 | Word-level Hebrew/Aramaic/Greek tags plus verse-level language and mixed-language notes. Daniel 2:4, Ezra, and Aramaic words in the Gospels are represented. | words.lang, verses.lang, lang_tags<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `language_switch_events` | Language-switch events | implemented | 4 | 298 language tags, including curated events with context and reason (e.g. Daniel's Hebrew→Aramaic switch at the Chaldeans' reply) and word-level Aramaic runs. | lang_tags<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `language_purpose` | Language purpose / register per chunk | implemented | 3 | 31,102 verses labeled liturgical, official, common, or trade/administration, with language, period, confidence, and a reason note. Register is heuristic and section-sensitive. | language_purpose<br>cli, mcp, http | Ezekiel 27 and Revelation 18 are tagged trade/administration; Psalms liturgical; legal codes official. _(confidence: heuristic)_ |
| `language_period` | Language period | implemented | 3 | Period/date string inherited from book context, e.g. c. 593–571 BC for Ezekiel or c. AD 90–96 for Revelation. | language_purpose.period, book_context.date<br>cli, mcp | Dates are traditional/approximate and should be presented as such. _(confidence: medium)_ |
| `source_language_audit` | Source-language audit | implemented | 3 | Tracks verses with no original-language token row. Eight NT verses are translation-only: 2Cor 13:13–14, John 7:53, Phil 1:16–17, and Rom 16:25–27. | verses.lang_note<br>cli, mcp | These are versification/textual gaps, not claims that the verses are absent from the canon. _(confidence: high)_ |

### Syntax and discourse

Clause segmentation, syntax trees, discourse markers, literary devices, genre, speaker/addressee, rhetoric.

| ID | Channel | Status | Maturity | What it does | Storage and access | Pitfalls / notes |
|---|---|---|---:|---|---|---|
| `clause_segmentation` | Clause segmentation | partial | 2 | Chunks are verse-level (sof pasuq / Greek clause), with punctuation and morphology available, but there is no automatic clause tree. | chunks, words<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `syntax_trees` | Syntax trees | ideal-only | 0 | Dependency or constituency trees per clause, with heads, modifiers, and semantic roles. | —<br>none | Requires a parser trained on Hebrew/Aramaic/Greek or manual annotation. _(confidence: none)_ |
| `discourse_markers` | Discourse markers | partial | 2 | Connectives and particles are visible in morphology and glosses (e.g. καί, δέ, γάρ, כִּי, וְ), but there is no dedicated marker index or force ranking. | words, lexicon<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `literary_devices` | Literary devices | partial | 1 | Chiasm, inclusio, parallelism, irony, and metaphor are partly exposed through commentary and genre, but not systematically tagged. | commentary<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `genre_tags` | Genre tags | implemented | 4 | All 66 books have genre and register labels, such as narrative, law, prophecy, wisdom, gospel, epistle, and apocalyptic. | book_context.genre<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `speaker_addressee` | Speaker / addressee | ideal-only | 0 | Who speaks, who is addressed, and how the audience changes within a pericope. | —<br>none | Could be seeded from commentary and speech verbs. _(confidence: none)_ |
| `narrative_timeline` | Narrative timeline | partial | 2 | Book-level dates and order are present; event sequencing and relative chronology within a narrative are not modeled. | book_context.date<br>cli, mcp | Partial: coverage or automation is incomplete. _(confidence: low)_ |
| `poetry_prose` | Poetry / prose structure | partial | 2 | Genre labels distinguish poetic books and prophetic poetry, but line breaks, cola, and parallelism are not stored. | book_context.genre, words<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `rhetorical_structure` | Rhetorical structure | ideal-only | 0 | Argument structure, climax, chiasm, and rhetorical questions mapped across a pericope or letter. | —<br>none | Not implemented or sourced yet. This is a build-plan channel, not a working feature. _(confidence: none)_ |

### Cross-reference and topical

Cross-references, book overlap, Synoptic parallels, OT-in-NT, topics, character/place graphs, thematic trails.

| ID | Channel | Status | Maturity | What it does | Storage and access | Pitfalls / notes |
|---|---|---|---:|---|---|---|
| `cross_references` | Cross-references | implemented | 5 | 256,649 OpenBible community cross-references, ranked by votes, with linked verse text and reference labels. | cross_refs<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `book_cross_refs` | Book cross-references / overlap | implemented | 4 | 792 book-to-book overlap edges, scored by shared cross-reference targets. For example, Romans links strongly to Psalms, Acts, 1 Corinthians, John, and Isaiah. | book_overlap<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `synoptic_parallels` | Synoptic parallels / harmony | partial | 2 | Shared references and Gospel passages can be found through cross-references and FTS, but there is no curated Synoptic harmony table. | cross_refs, verses<br>cli, mcp | Partial: coverage or automation is incomplete. _(confidence: medium)_ |
| `ot_nt_quotations` | OT in NT quotations / allusions | partial | 2 | Cross-references and text search expose many quotations, but there is no curated quotation/allusion index with direction and wording. | cross_refs, verses_fts<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `topical_index` | Topical index | implemented | 5 | 373,712 links from Nave's Topical Bible and Torrey's Topical Textbook to verses, searched by topic or verse. | topics<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `character_graph` | Character graph | partial | 2 | Characters and references are present, but relationships (father/son, king/subject, disciple/teacher) are not yet edges. | characters<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `place_graph` | Place graph | partial | 2 | Places and references are present, but routes, distances, regions, and containment are not modeled. | places<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `thematic_trails` | Thematic trails | partial | 3 | Topics, cross-references, and book overlap can be chained manually; there is no saved trail object yet. | cross_refs, topics, book_overlap<br>cli, mcp | Partial: coverage or automation is incomplete. |

### History, culture, background

Book context, ANE background, archaeology, timeline, customs, legal/economic institutions, manuscript history, source criticism.

| ID | Channel | Status | Maturity | What it does | Storage and access | Pitfalls / notes |
|---|---|---|---:|---|---|---|
| `book_context` | Book context | implemented | 4 | All 66 books have author/tradition, date, genre, audience, purpose, language register, and summary. | book_context<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `ane_background` | Ancient Near East background | partial | 2 | SAHD cultural tags, book context, and commentary provide some ANE background; there is no full ANE text corpus or comparative-law database. | domains, commentary<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `archaeology` | Archaeology | ideal-only | 0 | Site reports, stratigraphy, artifacts, and material-culture links tied to places and periods. | —<br>none | Requires licensed site data or public archaeological inventories. _(confidence: none)_ |
| `historical_timeline` | Historical timeline | partial | 2 | Book-level date ranges exist; there is no synchronised event timeline across Israel, Assyria, Babylon, Persia, Greece, and Rome. | book_context.date<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `social_customs` | Social / cultural customs | partial | 2 | Commentary and SAHD tags expose customs such as kinship, purity, patronage, and honor/shame, but there is no custom index. | domains, commentary<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `legal_economic` | Legal / economic institutions | partial | 2 | Language-purpose tags mark legal codes and trade/administration sections; no dedicated legal or economic institution database. | language_purpose, domains<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `manuscript_history` | Manuscript history | partial | 1 | Source registry and textual variants provide provenance clues; no full manuscript catalog or scribal-history timeline. | source_registry, variants<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `source_criticism` | Source criticism / documentary hypotheses | ideal-only | 0 | Documentary, redaction, and source hypotheses with evidence and counter-evidence. | —<br>none | Interpretive and contested; must be labeled as a model, not text. _(confidence: none)_ |

### Interpretation and reception

Scholar commentary, Jewish interpretation, Patristics, medieval/Reformation/modern commentary, confession, reception, systematics, application.

| ID | Channel | Status | Maturity | What it does | Storage and access | Pitfalls / notes |
|---|---|---|---:|---|---|---|
| `scholar_commentary` | Scholar commentary | implemented | 4 | 15,046 public-domain commentary entries: John Calvin (13,106) and F. B. Meyer (1,940). | commentary<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `jewish_interpretation` | Jewish interpretation | on-demand | 3 | Sefaria fetch/cache for Rashi, Ibn Ezra, and Ramban; offline Targum Onkelos, Jonathan, and Writings. Network is needed on first fetch. | commentary, ancient_versions<br>cli, mcp, http | Respect Sefaria's terms and rate limits; results are cached locally. _(confidence: high)_ |
| `patristic_commentary` | Patristic commentary | ideal-only | 0 | Greek/Latin fathers and early Christian interpreters, with translation, provenance, and theological tradition tags. | —<br>none | Sources include public-domain ANF/NPNF, but not yet ingested. _(confidence: none)_ |
| `medieval_commentary` | Medieval commentary | partial | 2 | Rashi, Ibn Ezra, and Ramban are available on demand through Sefaria; Christian medieval commentary is not yet ingested. | commentary<br>cli, mcp, http | Partial: coverage or automation is incomplete. |
| `reformation_commentary` | Reformation commentary | partial | 2 | Calvin is fully ingested; the Geneva Bible text and notes are not separated, and Lutherian/Anabaptist commentary is absent. | commentary, translations<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `modern_critical_commentary` | Modern critical commentary | ideal-only | 0 | Modern historical-critical, literary, and social-scientific commentary with citations and contested positions. | —<br>none | Copyright and licensing are the main blockers. _(confidence: none)_ |
| `confessional_traditions` | Confessional / tradition tags | ideal-only | 0 | Labels for Catholic, Orthodox, Lutheran, Reformed, Anabaptist, Anglican, Baptist, Pentecostal, and other readings. | —<br>none | Not implemented or sourced yet. This is a build-plan channel, not a working feature. _(confidence: none)_ |
| `reception_history` | Reception history | partial | 1 | Commentary and translation history give a thin reception trail; there is no curated history of interpretation by era and region. | commentary<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `systematic_theology` | Systematic theology topics | partial | 3 | Nave/Torrey topics and semantic domains support theological retrieval, but there is no systematic-theology schema (doctrine, proof-texts, positions). | topics, domains<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `application_sermon` | Application / sermon notes | partial | 2 | F. B. Meyer and Calvin provide devotional and pastoral material; there is no sermon outline or application generator beyond the agent prompt. | commentary<br>cli, mcp | Partial: coverage or automation is incomplete. |

### Search, agent, infrastructure

FTS, vector search (planned), MCP, HTTP API, CLI, source registry, caching, notes, plans, export, plugins, compliance, evaluation.

| ID | Channel | Status | Maturity | What it does | Storage and access | Pitfalls / notes |
|---|---|---|---:|---|---|---|
| `full_text_search` | Full-text search | implemented | 5 | SQLite FTS5 over KJV, Hebrew, Greek, and enriched gloss text, with filters for testament, book, and translation. | verses_fts<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `semantic_vector_search` | Semantic / vector search | ideal-only | 0 | Embedding search over verses, pericopes, commentary, and topics for meaning-based retrieval. | —<br>none | No NumPy/sentence-transformers/Ollama installed yet; FTS is the current retrieval path. _(confidence: none)_ |
| `mcp_server` | MCP stdio server | implemented | 5 | Newline-delimited JSON-RPC MCP server with 37 tools, including `levi_whoami`, `levi_user_notebook`, and `levi_user_remember`, plus initialize instructions that name the current user and study/recall prompts for agent clients. | levi_engine/mcp.py<br>mcp | The MCP process resolves identity server-side. It never asks the client or the model for a password, API key, session token, or user id. |
| `http_api` | HTTP API | implemented | 4 | Local JSON HTTP API with the same query surface as the CLI and MCP server, including `/whoami`, `/users`, `/user/notebook`, `/user/remember`, overview, Sefirot threads/mesh/path/review, and doctor endpoints. Identity is resolved server-side. | levi_engine/api.py<br>http | Unauthenticated and localhost-bound. The optional `X-Levi-User` header is ignored unless `LEVI_TRUST_USER_HEADER=1` and must only be set by an authenticated local proxy; the browser and the model must never choose an identity. |
| `cli` | CLI | implemented | 5 | Standalone `bin/levi` launcher with verse, chapter, interlinear, word, search, crossref, topic, commentary, language, context, ask, purpose, chunks, overlap, character, Sefaria, notes, Sefirot (including study scan/threads/mesh and Markdown export), `whoami`, `user list/show/remember/scan`, overview, doctor, backup, restore, and build commands. The default context page is quiet; `--full` adds lexical detail. Running with no command shows the overview and current user. | levi_engine/cli.py<br>cli | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `source_registry` | Source registry | implemented | 4 | Tracks source name, kind, license, path, status, row count, and notes for every bundled or on-demand source. | source_registry<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `caching_offline` | Caching / offline use | implemented | 4 | The main database is local and offline; Sefaria results are cached in commentary/ancient_versions after first fetch. | data/db/levi.db<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `notes_annotations` | Notes / annotations | implemented | 3 | Local notes tied to references, with tags and timestamps. | notes<br>cli, mcp, http | Working in the current build; still limited by its source, coverage, and the honesty of the labels. |
| `sefirot` | Sefirot — verse-first notebook, study threads, and personal cross-references | implemented | 4 | Verse-first study memory. Layer 1 is Levi's notebook: title, body, scripture anchors, tags, confidence, provenance, and an optional parent note. A study thread is one Markdown file stored as `kind=study`; each `##` heading is a `kind=section` chunk used for search and organization, not as a matching key. The scanner extracts explicit scripture citations into `sefirot_ref_index`. `mesh` starts at a verse, returns its text and every memory anchored or personally linked there (study section or manual note), then follows the public `cross_refs` table to neighboring verses and their memories. Layer 2 is a set of typed personal cross-reference links owned by a note; each link targets a Bible verse or another Layer 1 entry. Recall searches the notebook and expands through links; trace retraces an engram tree; path finds the shortest visible connection; review shows notes worth revisiting; unlink removes one personal link; Markdown and Mermaid exports make the notebook portable. A registered user notebook is indexed as a `source=user` study thread and scoped by `user_id`, so personal context and shared studies coexist in one verse graph. | sefirot_nodes, sefirot_links, sefirot_ref_index, sefirot_fts, cross_refs, data/studies, data/users/*.md<br>cli, mcp, http | Verse references are the signal; section and thread names are labels for where a memory lives. Layer 1 references Layer 2 and may also reference Layer 1. Study scanning is an explicit sync, not a watcher; references must be written as explicit citations and `###` stays inside its `##` chunk. `mesh --depth` follows Bible cross-references up to three steps and does not use embeddings or section-title similarity. Seed notes are clearly marked examples, not doctrine. CLI: `levi sefirot ...`; MCP: `levi_sefirot_*`; HTTP: `/sefirot/*`. User notebooks are scanned by the same command and filtered by `user_id` in mesh, recall, threads, show, trace, path, review, list, and exports. The graph is automatically computed from explicit similarity signals (for now shared verse references and Bible cross-references); future edge types may add chunks, semantic similarity, and other user content. _(confidence: working)_ |
| `reading_plans` | Reading plans | ideal-only | 0 | Plans by book, theme, feast, or doctrine, with progress and notes. | —<br>none | Not implemented or sourced yet. This is a build-plan channel, not a working feature. _(confidence: none)_ |
| `export_citation` | Export / citation | partial | 2 | Context can be exported as JSON or Markdown, but there is no citation manager, BibTeX, or source-page formatter. | context_json, context_markdown<br>cli, mcp, http | Partial: coverage or automation is incomplete. |
| `audio_tts` | Audio / TTS | ideal-only | 0 | Read verses and commentary aloud, with language-aware pronunciation. | —<br>none | Not implemented or sourced yet. This is a build-plan channel, not a working feature. _(confidence: none)_ |
| `collaboration` | Collaboration | ideal-only | 0 | Shared notes, trails, plans, and commentary across users. | —<br>none | Not implemented or sourced yet. This is a build-plan channel, not a working feature. _(confidence: none)_ |
| `plugin_api` | Plugin API | ideal-only | 0 | Stable hooks for adding channels, parsers, display layers, and agent tools. | —<br>none | Not implemented or sourced yet. This is a build-plan channel, not a working feature. _(confidence: none)_ |
| `rate_limit_compliance` | Rate-limit / license compliance | partial | 3 | Sefaria calls are spaced and cached; LXX is CC BY-NC-SA; SDBH is CC BY-SA; STEPBible is CC BY. No automated license gate yet. | source_registry<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `versioning_provenance` | Versioning / provenance | partial | 2 | Source registry and DB build steps record provenance, but there is no immutable build manifest, checksum, or schema-version migration system. | source_registry<br>cli, mcp | Partial: coverage or automation is incomplete. |
| `benchmark_eval` | Benchmark / evaluation | ideal-only | 0 | Golden questions, retrieval recall, citation accuracy, and hallucination checks for the agent. | —<br>none | Needed before claiming 'maximally broad' means 'reliable'. _(confidence: none)_ |
| `multilingual_ui` | Multilingual UI | partial | 1 | Translations and original languages are available; there is no localized interface or parallel display UI beyond CLI/API JSON. | translations<br>cli, http | Partial: coverage or automation is incomplete. |
| `security_privacy` | Security / privacy | partial | 2 | Local SQLite, no authenticated accounts, no telemetry. A local user identity registry exists, but identity is ambient and the HTTP API still binds to localhost by default. | data/db/levi.db; data/users.json<br>cli, http | Do not expose the API publicly without auth/reverse proxy. The optional trusted user header must only be set by an authenticated server-side proxy. _(confidence: medium)_ |
| `local_user_identity` | Local user identity and personal notebook | implemented | 3 | A JSON user table at `data/users.json` defaults to Damian. Identity is resolved server-side from an explicit trusted id, `LEVI_USER`, the OS account, or the registry default. No password, API key, or session token is stored or sent to the model. Each user has a Markdown notebook under `data/users/`; its `##` sections and explicit scripture references are scanned into Sefirot as a `source=user` study thread with `user_id` scoping. `levi whoami`, `levi user show/remember/scan`, MCP `levi_whoami`/`levi_user_notebook`/`levi_user_remember`, and HTTP `/whoami`, `/user/notebook`, `/user/remember` expose the feature. | data/users.json, data/users/*.md, sefirot_nodes.user_id<br>cli, mcp, http | The HTTP trusted header (`LEVI_TRUST_USER_HEADER=1`) is opt-in and is only safe behind an authenticated local proxy. Dedicated Ritual website accounts, passkeys/OAuth, and per-account authorization remain future work. The registry contains identity metadata only. _(confidence: high)_ |
| `backup_restore` | Backup / restore | implemented | 4 | Online SQLite backup with PRAGMA quick_check, retention pruning, and an offline restore that requires --yes, snapshots the current database first, and verifies the restored copy. | data/db/levi.db, data/backups<br>cli, mcp | MCP exposes backup only; restore is CLI-only because it replaces the live database. There is still no scheduler or schema-version migration workflow. _(confidence: high)_ |

## Cross-cutting shortcomings

These are the problems that affect many channels at once, so they do not belong to one table row.

- **Uneven depth.** A channel can be “implemented” and still be shallow. The maturity score and the notes are more honest than the status word alone.
- **Source quality is not uniform.** Some sources are public-domain, some are CC BY, some are CC BY-SA, and the LXX is CC BY-NC-SA. Licensing is not enforced by code.
- **Word alignment is approximate.** Verse alignment is exact; KJV word-to-original-word alignment is not automatic. Do not quote a word as if it were a one-to-one match without checking.
- **Versification is incomplete.** Psalm LXX numbering is corrected; other books still have local differences. Vulgate and Hebrew numbering need a fuller crosswalk.
- **Not all original-language verses have tokens.** Eight NT verses are translation-only: 2Cor 13:13–14, John 7:53, Phil 1:16–17, and Rom 16:25–27.
- **The Aramaic bridge is a reconstruction aid.** It is keyed by Greek Strong’s number and confidence. It is not a manuscript and not a claim about Jesus’ exact words.
- **No syntax, no semantics engine.** There are no dependency trees and no embedding search. Chunks and FTS are the current structural tools.
- **Commentary is mostly old and public domain.** Calvin and F. B. Meyer are useful but not a balanced modern commentary set.
- **The API is local-only.** It has no auth, rate limits, or user accounts. Do not expose it publicly without protection.
- **Backups are manual but checked.** `bin/levi backup` uses SQLite’s online backup API and `quick_check`; `restore` is offline and snapshots the current DB first. There is no scheduler and no schema-version migration table; retention is only the `--keep` count.
- **Study-thread indexing is source-dependent.** The scanner indexes explicit citations only; it does not resolve pronouns, allusions, or semantic themes. Its `##` boundary is deliberate. Re-scan after edits; the database does not watch the folder.

## Known data gaps

- Eight NT verses have no TAGNT token row (2Cor 13:13–14; John 7:53; Phil 1:16–17; Rom 16:25–27). They are translation-only and flagged in verses.lang_note.
- KJV word-level alignment to Hebrew/Greek is not automatic; alignment is exact at verse level and token-level within the original languages.
- The Aramaic bridge is a labeled scholarly proxy, not a manuscript or a claim about Jesus' exact words.
- LXX versification is corrected for Psalms but not fully normalized for every book; Vulgate and local Hebrew numbering also need a crosswalk.
- Textual apparatus is STEPBible-level, not a full BHS/NA28 apparatus with all witnesses.
- No syntax trees, clause parser, semantic vector search, or full ANE/archaeology/GIS layer yet.
- No Matthew Henry, JFB, Clarke, Patristic, or modern critical commentary bundled; Sefaria is on-demand.
- Character/place classification from TIPNR is heuristic and still contains some group/place noise.
- Peshitta NT has 7,440 verses and Peshitta OT 23,072; coverage is broad but not identical to the KJV spine.
- HTTP API is unauthenticated and should stay bound to localhost unless fronted by auth.
- License care is required: LXX is CC BY-NC-SA; SDBH is CC BY-SA; STEPBible is CC BY; Sefaria text licenses vary.
- The database is a 607 MB SQLite file; it is untracked and should be backed up separately, not committed.
- Sefirot is a working verse-first study graph, not a finished knowledge base. Eight starter notes and eight generated studies are examples; meaningful recall depends on Levi adding and refining personal work.
- Sefirot has no visual graph editor or embeddings yet. It uses SQLite FTS5, explicit notebook anchors and Layer 2 links, `sefirot_ref_index`, and the public Bible `cross_refs` table; semantic recall would be a later augmentation.
- Sefirot study scanning is a manual sync over `data/studies/`. It extracts explicit citations only, treats each `##` heading as one storage chunk, and keeps `###` inside that chunk; unusual or implicit references can be missed.
- The mesh follows the verse text, anchored or linked memories, and Bible cross-references. Section and thread names are deliberately not used as matching keys; a renamed section does not change the verse signal.

## Sources and licenses

| Source | Kind | License | Status | What it supplies |
|---|---|---|---|---|
| Scrollmapper Bible Databases | translations | Public domain (check individual translation) | bundled | KJV, ASV, NHEB, YLT, Darby, BBE, Webster, Geneva 1599, Vulgate. |
| STEPBible TAHOT/TAGNT + TBESH/TBESG/TIPNR/TFLSJ | original_language / lexicon / names | CC BY 4.0 | bundled | Hebrew/Greek tokens, morphology, glosses, brief lexicons, proper names, LSJ extract. |
| OpenBible cross references | cross_reference | CC BY | bundled | 256,649 links with votes. |
| Septuagint (Rahlfs 1935) | ancient_version | CC BY-NC-SA 4.0 | bundled | Non-commercial license; Psalm numbering offset implemented. |
| Semantics of Biblical Hebrew/Greek (SDBH/SDBG) | semantic_domains | CC BY-SA 4.0 | bundled | 25,129 domain links. |
| Semantics of Ancient Hebrew Database | cultural / semantic | CC BY 4.0 | bundled | Cultural and semantic tags. |
| Open Scriptures Strong's dictionaries | lexicon | Public domain | bundled | Hebrew and Greek Strong's entries. |
| Nave's Topical Bible | topical | Public domain | bundled | 327,010 links. |
| Torrey's Topical Textbook | topical | Public domain | bundled | 46,702 links. |
| John Calvin Commentaries | commentary | Public domain | bundled | 13,106 entries. |
| F. B. Meyer, Through the Bible Day by Day | commentary | Public domain | bundled | 1,940 entries. |
| Aramaic Root Atlas — Peshitta, Targums, cognates | ancient_version / cognates | Apache 2.0 | bundled | Peshitta OT/NT, Targum Onkelos/Jonathan/Writings, 1,642 cognate roots. |
| Sefaria API (Rashi, Ibn Ezra, Ramban, Targum) | commentary / ancient_version | CC BY / public domain (varies by text) | on-demand | Fetch one verse/chapter at a time; cached in SQLite. Respect terms and rate limits. |
| Local curation / engine | metadata | Project-local | bundled | Book context, language events, purpose overrides, Aramaic bridge, schema, queries, the Sefirot notebook graph, and the Markdown study-thread scanner. |
| Matthew Henry / JFB / Clarke / Patristics | commentary | Public domain (mostly) | not sourced | Not yet bundled. Public-domain sources exist but need clean structured files. |
| BDB / HALOT / BDAG / TDNT / NIDOTTE | lexicon | Copyrighted | not sourced | Not bundled for licensing reasons. LSJ extract and TBESH/TBESG are the current public-domain-ish substitutes. |
| Hebrew/Greek syntax trees | syntax | Varies | not sourced | No parser/treebank installed. Clause-level chunks are the placeholder. |
| ANE corpus / archaeology / GIS | background | Varies | not sourced | Book context, SAHD, and commentary only. |

## Study pipeline

The intended order matters: text first, interpretation later, personal recall before synthesis.

1. **Resolve** — Parse the reference, resolve the book, and emit a canonical verse ID. Flag chapter-only, range, or ambiguous refs.  
   Channels: canonical_verse_spine, versification_mapping
2. **Read** — Pull the verse in the requested translations, plus the original-language tokens and chunk type.  
   Channels: kjv_text, translation_compare, hebrew_masoretic_text, greek_nt_text, original_language_chunks
3. **Aligned words** — Show each token with surface, transliteration, Strong's, lemma, root, morphology, gloss, and all lexical senses. Never reduce a word to one gloss.  
   Channels: alignment_layer, strongs, lemma, roots, morphology, interlinear_gloss, lexical_ambiguity
4. **Language layer** — State the language(s), any switch and its reason, the register, and the period. For mixed verses, explain which words are which language.  
   Channels: language_tags, language_switch_events, language_purpose, language_period, spoken_written_register
5. **Witnesses** — Compare ancient versions and variants. Label reconstruction vs manuscript vs translation. Quote the actual wording when useful.  
   Channels: septuagint, vulgate, peshitta, targums, ancient_versions, textual_apparatus, critical_texts
6. **Aramaic bridge** — For Greek NT words, add the Aramaic/Syriac proxy where available, with confidence. Do not present the bridge as the words Jesus spoke.  
   Channels: koine_aramaic_bridge, aramaic_cognates, information_loss, spoken_written_register
7. **Context web** — Add cross-references, topics, characters, places, genre, and book context. Separate text from background.  
   Channels: cross_references, book_cross_refs, topical_index, characters, places_gis, book_context, genre_tags, historical_timeline
8. **Recall** — Search Levi's notebook for prior notes and personal cross-references. Retrace the engram path and state what is already settled, what is still a question, and what has changed.  
   Channels: sefirot, notes_annotations
9. **Interpretation** — Add commentary and reception only after the text layer. Label the interpreter, era, and tradition. Keep application distinct from exegesis.  
   Channels: scholar_commentary, jewish_interpretation, reception_history, systematic_theology, application_sermon
10. **Synthesize** — Answer in layers: what the text says; what the original languages add; what the witnesses show; what context suggests; what Levi has already learned; what interpreters have said; what is uncertain. Cite channel + source.  
   Channels: all

## Priorities

1. **Use Sefirot.** Add notes and links from real study sessions, and keep the Markdown study threads in `data/studies/` current. The graph becomes useful only when it has Levi’s actual questions and corrections.
2. **Guard the core.** Keep the verse spine, token coverage, FTS, and `doctor` checks green after every build.
3. **Improve alignment.** Add a proper KJV-to-original alignment and a fuller LXX/Vulgate versification crosswalk.
4. **Broaden commentary carefully.** Add public-domain Matthew Henry/JFB/Clarke if clean structured files can be sourced, and label every interpreter.
5. **Add regression tests.** Sefirot, MCP protocol shape, backup/restore, and the core parser/schema have tests; the other query channels need the same treatment, especially reference parsing, purpose, and API serialization.
6. **Plan for retrieval, not just storage.** If embeddings are added later, keep them as an augmentation layer and preserve the explicit, retraceable links.
7. **Keep protecting the data.** Backup and restore now exist; add a scheduler, a schema version, and a migration check before the database grows further.

## Verification

Last verified with the commands below. Re-run them after a build or schema change.

```bash
bin/levi doctor
bin/levi overview
bin/levi sefirot stats
bin/levi sefirot scan
bin/levi sefirot threads
bin/levi sefirot mesh "John 6:35"
bin/levi sefirot recall "Logos" --depth 2
bin/levi sefirot review
bin/levi context "John 1:1"
python3 -m unittest discover -s tests -v   # 45 tests
```

---

_This document is generated by `scripts/build_matzav.py`. The channel rows come from `docs/Levi-Channels.json`; the module and Sefirot notes are maintained in the generator. When the system changes, rerun the generator so the snapshot stays honest._
