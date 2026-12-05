#!/usr/bin/env bash
# Creates .env from .env.example, replacing every CHANGE_ME with a fresh random secret.
# Never overwrites an existing .env (that would lock you out of existing data volumes).
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -f .env ]]; then
  echo ".env already exists - keeping it."
  exit 0
fi

while IFS= read -r line; do
  while [[ "$line" == *CHANGE_ME* ]]; do
    secret="$(openssl rand -hex 16)"          # 32 random hex chars
    line="${line/CHANGE_ME/$secret}"
  done
  printf '%s\n' "$line"
done < .env.example > .env

chmod 600 .env                                # only your user can read it
echo "Created .env with random local dev credentials."
