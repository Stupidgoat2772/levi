# Levi

A general-purpose Biblical truth engine with one HTTP door.

Levi answers everything with one call shape: **the verse reference is the signal.**

## The API

```bash
LEVI_DB_PATH=/path/to/levi.db python3 -m levi_engine.api --port 8777
```

| Call | What it returns |
|---|---|
| `GET /verse?ref=John 3:16` | the text |
| `GET /interlinear?ref=John 3:16` | word-by-word original-language data |
| `GET /context?ref=John 3:16` | cultural + book context |
| `GET /language?ref=Daniel 2:4` | language profile |
| `GET /purpose?ref=Ezekiel 27` | register/purpose |
| `GET /chunks?ref=Genesis 1:1` | pericope chunks |
| `GET /crossref?ref=Rom 8:28` | ranked cross-references |
| `GET /search?q=living water` | FTS across the whole Bible |
| `GET /sefirot/mesh?ref=John 6:35` | the study mesh |
| `/sefirot/*` | notebook mind-map families |
| `POST /user/remember` | one factual memory |

Identity resolves server-side (`LEVI_TRUST_USER_HEADER=1` + `X-Levi-User`
only from a trusted gateway — never from browsers direct).

## Layout

- `levi_engine/` — the engine + tiny stdlib HTTP API (ThreadingHTTPServer)
- `bin/levi` — CLI entrypoint (mcp mode included)
- `relay/` — generation relay streamed to Ritual
- `deploy/` — Docker packaging, Caddy doors, host runbook
- `docs/` — sitrep and design notes
- `data/users/` — user notebooks (personal context, not doctrine)
- `data/engram/Engram.md` — durable memory append-only
- `tests/` — engine + threads + sefirot coverage

Deployment (image, compose, Caddy) lives in `deploy/`; it builds from the repo
root so the engine and its packaging cannot drift. Ritual (the study client)
is a separate repository and consumes this API.

The brain (`levi.db`, ~600 MB SQLite in WAL) is a local volume on the host —
never committed. Point at it with `LEVI_DB_PATH`.

## Hosting (the beating heart)

```bash
docker build -t levi .
docker run -d --name levi   -v /path/to/levi.db:/data/levi.db:ro   -e LEVI_API_KEY=change-me   -p 8777:8777 levi
```

## One API for Ritual

`GET /query?ref=<ref>&caps=text,interlinear,context,language,purpose,chunks,crossref,ancient`
answers everything in one call. Ritual (and any other client) talks only to this door;

```
GET /interlinear?ref=...   -> right-panel words
GET /context?ref=...       -> place/time/culture
GET /chunks?ref=...        -> pericope boundaries
GET /verse?ref=...         -> text + ancient versions
```

Results for a given ref are immutable: cache them hard (HTTP `Cache-Control`
or a client-side chapter cache) and the browser never re-asks.
