# Levi on a VPS — the beating heart gets a real address

Levi is a scripture-only read door. One container, one volume (the brain),
one API key. ~600 MB disk, trivial CPU.

## 1. Buy a VPS

Any 1-vCPU/1GB box with ≥5 GB disk works (Hetzner CX22, DigitalOcean $6,
Vultr). Note its IP — call it `1.2.3.4`.

## 2. Provision it (as root)

```bash
ssh root@1.2.3.4
apt update && apt install -y docker.io docker-compose-plugin rsync
mkdir -p /opt/levi
```

## 3. From this machine

```bash
# a) upload the repo (code only — the DB is gitignored)
rsync -avz --exclude .git --exclude data ./ root@1.2.3.4:/opt/levi/

# b) upload the brain (~600 MB, a few minutes)
LEVI_DB_LOCAL=/home/damian/Documents/ENGRAM1/Dirac-Sea/Levi-s-Soul/data/db/levi.db
scp "$LEVI_DB_LOCAL" root@1.2.3.4:/opt/levi/levi.db

# c) key + launch
ssh root@1.2.3.4
cd /opt/levi
echo 'LEVI_API_KEY=<same key as local .env>' > .env
LEVI_DB_LOCAL=/opt/levi/levi.db docker compose up -d --build
curl -H "Authorization: Bearer <key>" http://localhost:8777/health
```

Open the port to the world — it is a public read door (no key, CORS *, immutable). The real guard is rate limiting (accepted open issue) + HTTPS via Caddy when a domain exists:

```bash
ufw allow 8777/tcp   # or restrict to Vercel's IP ranges if you're strict
```

## 4. Point Ritual at it

- Vercel env: `LEVI_API_URL=http://1.2.3.4:8777` (Vercel proxies for browsers — no mixed-content)
- Local `.env.local`: same URL
- Direct client pings once a domain exists: `caddy reverse-proxy --from <domain> --to localhost:8777`

## 5. Updating the brain (after a rebuild)

```bash
LEVI_HOST=root@1.2.3.4 ./scripts/sync-db.sh
```

That rsyncs the new `levi.db`, swaps it in, and restarts Levi — seconds of
downtime, nobody notices.

## HTTPS (when you buy a domain)

`docker run -d -p 80:80 -p 443:443 --name caddy -v $PWD/Caddyfile:/etc/caddy/Caddyfile caddy`
with a one-line Caddyfile:

```
levi.yourdomain.com {
    reverse_proxy localhost:8777
}
```

Then `LEVI_API_URL=https://levi.yourdomain.com`. Optional; the keyed http
endpoint works fine for the demo.
