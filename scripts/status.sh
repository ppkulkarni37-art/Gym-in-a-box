#!/usr/bin/env bash
# One-page overview: networks, containers per zone, clusters, URLs, RAM.
set -uo pipefail
cd "$(dirname "$0")/.."
[[ -f .env ]] && set -a && . ./.env && set +a

hdr() { printf '\n\033[1m== %s\033[0m\n' "$1"; }

hdr "Zone networks"
scripts/networks.sh status

hdr "Containers (zone = networks joined)"
# (separate calls: several --filter label= flags in one call are AND-ed, not OR-ed)
ids=$(docker ps -q --filter label=com.docker.compose.project=gym-cloud; \
      docker ps -q --filter label=com.docker.compose.project=gym-dmz; \
      docker ps -q --filter name=k3d-)
if [[ -n "$ids" ]]; then
  docker inspect -f '{{.Name}}|{{.State.Status}}{{if .State.Health}} ({{.State.Health.Status}}){{end}}|{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}' $ids \
    | sed 's|^/||' | sort -t'|' -k3 | column -t -s'|'
else
  echo "  (none running)"
fi

hdr "Kubernetes clusters"
scripts/k8s.sh status 2>/dev/null || echo "  (none)"

hdr "URLs"
cat <<EOF
  MinIO console   http://127.0.0.1:${MINIO_CONSOLE_PORT:-9001}   (user/pass: MINIO_ROOT_USER / MINIO_ROOT_PASSWORD in .env)
  MinIO S3 API    http://127.0.0.1:${MINIO_API_PORT:-9000}
  MLflow UI       http://127.0.0.1:${MLFLOW_PORT:-5000}
  Cloud registry  http://127.0.0.1:${REGISTRY_PORT:-5001}/v2/_catalog
  DMZ mirror      http://127.0.0.1:${DMZ_MIRROR_PORT:-5002}/v2/_catalog
  Argo UI         http://127.0.0.1:${ARGO_UI_PORT:-2746}
  kubectl         --context k3d-training | --context k3d-operations
EOF

hdr "Memory"
ids=$(docker ps -q)
[[ -n "$ids" ]] && docker stats --no-stream --format '{{.Name}}\t{{.MemUsage}}' $ids | sort | column -t -s$'\t'
total=$( [[ -n "$ids" ]] && docker stats --no-stream --format '{{.MemUsage}}' $ids | awk '{v=$1; u=v; gsub(/[0-9.]/,"",u); gsub(/[A-Za-z]/,"",v); if(u=="GiB")v*=1024; if(u=="KiB")v/=1024; if(u=="B")v/=1048576; s+=v} END{printf "%.0f", s}')
echo "  containers total: ${total:-0} MiB"
free -h | awk 'NR==1 || /Mem|Swap/'
