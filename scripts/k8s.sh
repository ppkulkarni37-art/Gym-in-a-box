#!/usr/bin/env bash
# Creates / deletes the k3d clusters.
# Usage: scripts/k8s.sh up|down|status [training|operations|all]
set -euo pipefail
cd "$(dirname "$0")/.."

ARGO_CHART_VERSION=2.0.20          # argo/argo-workflows chart -> Argo Workflows v4.1.7
TRAINING=training
OPERATIONS=operations

log() { printf '  [%s] %s\n' "$1" "$2"; }
exists() { k3d cluster list -o json | jq -e --arg n "$1" 'any(.[]; .name == $n)' >/dev/null; }

# ---------------- training (cloud zone) ----------------
up_training() {
  if exists "$TRAINING"; then
    log "$TRAINING" "cluster exists, starting if stopped"
    k3d cluster start "$TRAINING" >/dev/null
  else
    log "$TRAINING" "creating cluster"
    k3d cluster create --config infra/k8s/training/k3d.yaml >/dev/null
  fi
  log "$TRAINING" "installing Argo Workflows (chart $ARGO_CHART_VERSION)"
  helm repo add argo https://argoproj.github.io/argo-helm >/dev/null 2>&1 || true
  helm repo update argo >/dev/null
  helm upgrade --install argo-workflows argo/argo-workflows \
    --version "$ARGO_CHART_VERSION" \
    --kube-context "k3d-$TRAINING" --namespace argo --create-namespace \
    -f infra/k8s/training/argo-values.yaml --wait --timeout 5m >/dev/null
  log "$TRAINING" "ready (Argo UI: http://127.0.0.1:${ARGO_UI_PORT:-2746})"
}

# ---------------- operations (OT zone) ----------------
up_operations() {
  local node="k3d-$OPERATIONS-server-0"
  if exists "$OPERATIONS"; then
    log "$OPERATIONS" "cluster exists, starting if stopped"
    docker start "$node" >/dev/null
  else
    log "$OPERATIONS" "creating cluster on zone-ot"
    # --api-port is required by k3d but unreachable on an internal network; we rewrite
    # the kubeconfig below to use the node's OT IP instead.
    # --wait=false: the node can only finish booting once it can reach the DMZ relays.
    k3d cluster create --config infra/k8s/operations/k3d.yaml \
      --api-port "127.0.0.1:${OPERATIONS_API_PORT:-6551}" \
      --volume "$PWD/infra/k8s/operations/k3d-entrypoint-nodeip.sh:/bin/k3d-entrypoint-nodeip.sh:ro@server:*" \
      --wait=false >/dev/null
  fi

  # Second "foot" in the DMZ, so the node can pull images from the relays.
  if ! docker inspect -f '{{json .NetworkSettings.Networks}}' "$node" | jq -e 'has("zone-ot-dmz")' >/dev/null; then
    docker network connect zone-ot-dmz "$node"
    log "$OPERATIONS" "connected to zone-ot-dmz"
  fi

  # The laptop (admin jump host) reaches the API on the node's OT IP.
  local ip
  ip="$(docker inspect -f '{{(index .NetworkSettings.Networks "zone-ot").IPAddress}}' "$node")"
  kubectl config set-cluster "k3d-$OPERATIONS" --server="https://${ip}:6443" >/dev/null
  log "$OPERATIONS" "kubeconfig -> https://${ip}:6443"

  log "$OPERATIONS" "waiting for node and system pods (images come via the DMZ)"
  local ctx="k3d-$OPERATIONS"
  for _ in $(seq 1 60); do
    kubectl --context "$ctx" get pods -n kube-system -l k8s-app=kube-dns --no-headers 2>/dev/null | grep -q . && break
    sleep 3
  done
  kubectl --context "$ctx" wait --for=condition=Ready node --all --timeout=180s >/dev/null
  kubectl --context "$ctx" -n kube-system wait --for=condition=Ready pod -l k8s-app=kube-dns --timeout=300s >/dev/null
  log "$OPERATIONS" "ready"
}

down_cluster() {
  if exists "$1"; then
    k3d cluster delete "$1" >/dev/null && log "$1" "deleted"
  fi
}

status() {
  k3d cluster list
  for c in "$TRAINING" "$OPERATIONS"; do
    exists "$c" || continue
    echo; echo "== k3d-$c"
    kubectl --context "k3d-$c" get nodes -o wide --request-timeout=5s 2>&1 | awk '{print $1, $2, $5, $6}' | column -t
    kubectl --context "k3d-$c" get pods -A --request-timeout=5s 2>&1 | awk 'NR==1 || $4 != "Completed"' | column -t
  done
}

action="${1:-}"; target="${2:-all}"
case "$action:$target" in
  up:training)     up_training ;;
  up:operations)   up_operations ;;
  up:all)          up_training; up_operations ;;
  down:training)   down_cluster "$TRAINING" ;;
  down:operations) down_cluster "$OPERATIONS" ;;
  down:all)        down_cluster "$OPERATIONS"; down_cluster "$TRAINING" ;;
  status:*)        status ;;
  *) echo "usage: $0 up|down|status [training|operations|all]" >&2; exit 2 ;;
esac
