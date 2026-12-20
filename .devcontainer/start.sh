#!/usr/bin/env bash
# Starts FRMS (db, api, web) whenever the codespace starts. Log: /tmp/frms-start.log
set -e
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  cp .env.example .env
  sed -i "s/^FRMS_DB_PASSWORD=.*/FRMS_DB_PASSWORD=$(openssl rand -hex 12)/" .env
fi

until docker info >/dev/null 2>&1; do sleep 2; done
docker compose up -d --build

# A Financial Pack workbook placed in ./data is loaded once, on the first start with an empty database.
until curl -sf http://localhost:8000/api/health >/dev/null; do sleep 2; done
WB=$(ls data/*.xlsx 2>/dev/null | head -n 1 || true)
if [ -n "$WB" ]; then
  if ! docker compose exec -T api python -c "import sys; from app.db import SessionLocal; from app.models import LevelMaster; sys.exit(0 if SessionLocal().query(LevelMaster).first() else 1)"; then
    docker compose exec -T api python -m app.seed --workbook "/data/$(basename "$WB")" --sample --sample-if-empty
  fi
fi
echo "FRMS-READY: open the forwarded port 8080"
