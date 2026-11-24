# Levi Relay

The generation relay — streams OpenRouter chat/study responses with **no
serverless duration cap**. This replaces Ritual's `/api/chat` + `/api/study`
(Vercel functions, 300s wall) with an always-on Node service that can stream a
max-reasoning long output for as long as the model needs.

## Why

Vercel serverless caps a function at 300s. `deepseek-pro-latest` at max
reasoning + 16384-token output takes 3+ minutes on long queries, so Vercel
kills the stream. This relay has no such limit.

## Security posture

- **Stateless.** No local state, no sessions, no writes except the credit spend.
- **No tool surface.** The model is text-only. Grounding (Levi scripture data)
  is fetched server-side and injected into the prompt — the model never
  "reaches out" to anything, so prompt injection can't touch the server.
- **JWT-authed.** Every request carries `Authorization: Bearer <supabase access
  token>`; the relay mirrors it into a Supabase client so RLS resolves to the
  caller. No service-role key needed.
- **CORS `*`** is fine because auth is the JWT, not the origin. Keep it behind
  Caddy + rate limiting.

## Endpoints

- `GET /health` → `{ ok: true, ts }`
- `POST /chat` → `{ messages: [{role,text}], mode: "free"|"pro" }` → streams `text/plain` markdown
- `POST /study` → `{ query }` → streams `text/plain` markdown

## Env vars

| var | default | notes |
|---|---|---|
| `PORT` | `8787` | |
| `SUPABASE_URL` | `https://ytdqqnhvcxqgtrllmimo.supabase.co` | |
| `SUPABASE_PUBLISHABLE_KEY` | `sb_publishable_...` | anon key, not secret |
| `RITUAL_AI_KEY_PAID` | — | OpenRouter paid key (required) |
| `RITUAL_AI_KEY_FREE` | — | OpenRouter free key (required) |
| `RITUAL_MODEL` | `~deepseek/deepseek-pro-latest` | paid model |
| `RITUAL_MODEL_FREE` | `nvidia/nemotron-3-ultra-550b-a55b:free` | free model |
| `RITUAL_MAX_TOKENS` | `16384` | pro output cap |
| `RITUAL_MAX_TOKENS_FREE` | `8000` | free output cap |
| `RITUAL_REASONING_EFFORT` | `high` | |
| `RITUAL_PRO_RATE_IN` / `RITUAL_PRO_RATE_OUT` | `0.19` / `3.03` | $/Mtok for cost |
| `RITUAL_PRO_DAILY_CAP_USD` | `15.00` | paid daily study cap |
| `LEVI_API_URL` | `http://127.0.0.1:8777` | grounding source (localhost if same box) |
| `LEVI_API_KEY` | — | optional, if Levi requires a bearer |

## Run

```bash
cd relay
npm install
node server.js
```

Or via Docker:

```bash
docker build -t levi-relay .
docker run -d -p 8787:8787 --env-file .env levi-relay
```

## Cutover

Once live, point the Ritual client at this relay (replace `/api/chat` →
`<relay>/chat`, `/api/study` → `<relay>/study`) and retire the Vercel routes.
