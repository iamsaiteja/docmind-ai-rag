#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
export DOCMIND_DB_PATH="$tmp/load.sqlite"
python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8765 --lifespan off --no-access-log &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" || true; rm -rf "$tmp"' EXIT
for i in {1..30}; do
  curl -fsS http://127.0.0.1:8765/ >/dev/null 2>&1 && break
  sleep 1
done
kill -0 "$pid"
python -m locust -f qa/locustfile.py --headless -u 100 -r 20 -t 20s --only-summary --csv "$tmp/result"
