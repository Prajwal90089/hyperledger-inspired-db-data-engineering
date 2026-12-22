#!/usr/bin/env bash
# Runs the whole platform on one computer for development. Needs Docker, Python 3.12+ and Node 20+.
#   infra/dev.sh setup   install, build, start Postgres and Besu, create keys and tables
#   infra/dev.sh run     start the app on http://localhost:8000 (Ctrl+C stops it)
#   infra/dev.sh stop    stop Postgres and Besu (data is kept)
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root/backend"
py=".venv/bin"

setup() {
  [ -d .venv ] || python3 -m venv .venv
  $py/pip install -q -e '.[dev]'
  (cd ../frontend && npm ci --silent && npm run build)
  docker start enhancex-postgres >/dev/null 2>&1 || docker run -d --name enhancex-postgres -p 127.0.0.1:5433:5432 \
    -e POSTGRES_USER=enhancex -e POSTGRES_PASSWORD=dev -v enhancex-postgres:/var/lib/postgresql/data postgres:16 >/dev/null
  curl -sf -X POST -H 'content-type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}' \
    http://127.0.0.1:8545 >/dev/null || ../infra/besu/dev-network.sh up
  docker image inspect enhancex-notebook:latest >/dev/null 2>&1 || docker build -t enhancex-notebook:latest ../infra/notebook
  if [ ! -f .env ]; then
    (umask 077 && printf 'EX_COOKIE_SECURE=false\nEX_PUBLIC_URL=http://localhost:8000\n' > .env)
  fi
  for _ in $(seq 30); do docker exec enhancex-postgres pg_isready -U enhancex >/dev/null 2>&1 && break; sleep 1; done
  $py/enhancex-admin init-keys
  $py/enhancex-admin migrate
  grep -q CHAIN_FACTORY .env || $py/enhancex-admin deploy-factory >> .env
  $py/enhancex-admin check
  echo "Ready. Create the first admin with:  cd backend && .venv/bin/enhancex-admin bootstrap --email YOU@EXAMPLE.COM"
}

run() {
  # The worker sends mail and writes to the blockchain. In development, mails are saved as files in backend/var/mail.
  $py/enhancex-worker & worker=$!
  trap 'kill $worker 2>/dev/null' EXIT
  $py/uvicorn enhancex.main:app --host 127.0.0.1 --port 8000
}

stop() {
  docker stop enhancex-postgres >/dev/null
  ../infra/besu/dev-network.sh down
}

case "${1:-}" in setup | run | stop) "$1" ;; *) sed -n 2,5p "$0"; exit 1 ;; esac
