# Levi deployment

Everything needed to run the scripture API and relay. The engine source is the
repo root (`levi_engine/`); this folder only holds packaging and host config.

- `Dockerfile` — image for `levi_engine.api` on port 8777
- `docker-compose.yml` — builds from the **repo root** (`context: ..`), mounts
  read-only data files (`levi.db`, `wordindex2.db`, `watcher.db`, `graph3d.json`)
- `Caddyfile` — public doors for the API + relay
- `DEPLOYMENT-NOTES.md`, `README-AGENT.md` — host runbook
- `vercel.json` — legacy front-door rewrite
- `graph3d.json` — brain graph payload

Place the read-only data files next to the compose file on the host (they are
not in git):

```
deploy/levi.db
deploy/wordindex2.db
deploy/watcher.db
deploy/graph3d.json
```

Then: `docker compose -f deploy/docker-compose.yml up -d --build`

Environment variables (`LEVI_API_KEY`, `LEVI_EMBED_*`) come from the host env;
never commit them.
