#!/usr/bin/env bash
# Creates / removes the Docker networks that represent the Purdue zones.
# Usage: scripts/networks.sh up|down|status
set -euo pipefail

# name            subnet           internal?  (internal = no route to the internet)
NETWORKS=(
  "zone-cloud     172.30.0.0/24    no"
  "zone-ot-dmz    172.30.1.0/24    yes"
  "zone-ot        172.30.2.0/24    yes"
)

up() {
  for row in "${NETWORKS[@]}"; do
    read -r name subnet internal <<<"$row"
    if docker network inspect "$name" >/dev/null 2>&1; then
      echo "  $name exists"
      continue
    fi
    flags=(--driver bridge --subnet "$subnet" --label project=gym-in-a-box)
    [[ "$internal" == yes ]] && flags+=(--internal)
    docker network create "${flags[@]}" "$name" >/dev/null
    echo "  $name created ($subnet, internal=$internal)"
  done
}

down() {
  for row in "${NETWORKS[@]}"; do
    read -r name _ _ <<<"$row"
    if docker network inspect "$name" >/dev/null 2>&1; then
      docker network rm "$name" >/dev/null && echo "  $name removed" \
        || echo "  $name still in use (stop its containers first)"
    fi
  done
}

status() {
  for row in "${NETWORKS[@]}"; do
    read -r name _ _ <<<"$row"
    if docker network inspect "$name" >/dev/null 2>&1; then
      docker network inspect -f \
        '{{.Name}}  subnet={{range .IPAM.Config}}{{.Subnet}}{{end}}  internal={{.Internal}}  containers={{len .Containers}}' "$name"
    else
      echo "$name  (missing)"
    fi
  done
}

case "${1:-}" in
  up) up ;;
  down) down ;;
  status) status ;;
  *) echo "usage: $0 up|down|status" >&2; exit 2 ;;
esac
