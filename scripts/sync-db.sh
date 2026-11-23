#!/usr/bin/env bash
# sync-db.sh — push the freshly-built brain to the VPS and restart Levi.
# Usage: LEVI_HOST=root@1.2.3.4 ./scripts/sync-db.sh
set -euo pipefail

HOST="${LEVI_HOST:?set LEVI_HOST, e.g. root@1.2.3.4}"
LOCAL_DB="${LEVI_DB_LOCAL:-/home/damian/Documents/ENGRAM1/Dirac-Sea/Levi-s-Soul/data/db/levi.db}"

echo "→ uploading ${LOCAL_DB} to ${HOST}:/opt/levi/levi.db"
rsync -avz --progress "${LOCAL_DB}" "${HOST}:/opt/levi/levi.db.new"
ssh "${HOST}" "cd /opt/levi && mv levi.db.new levi.db && docker compose restart levi"
echo "✓ brain swapped and Levi restarted"
