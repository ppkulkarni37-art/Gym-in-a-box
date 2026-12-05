#!/usr/bin/env bash
# Creates .env from .env.example, replacing every CHANGE_ME with a fresh random secret.
# If .env already exists, only variables that are missing from it are appended
# (existing values are never changed: that would lock you out of existing data volumes).
set -euo pipefail
cd "$(dirname "$0")/.."

fill() {  # replace each CHANGE_ME on a line with a new random secret
  local line="$1"
  while [[ "$line" == *CHANGE_ME* ]]; do
    line="${line/CHANGE_ME/$(openssl rand -hex 16)}"
  done
  printf '%s\n' "$line"
}

if [[ ! -f .env ]]; then
  while IFS= read -r line; do fill "$line"; done < .env.example > .env
  chmod 600 .env
  echo "Created .env with random local dev credentials."
  exit 0
fi

added=0
while IFS= read -r line; do
  [[ "$line" =~ ^([A-Z0-9_]+)= ]] || continue
  key="${BASH_REMATCH[1]}"
  if ! grep -q "^${key}=" .env; then
    fill "$line" >> .env
    echo "Added missing $key to .env"
    added=$((added + 1))
  fi
done < .env.example
[[ $added -eq 0 ]] && echo ".env is up to date."
exit 0
