#!/usr/bin/env bash
# Installs pinned CLI tools into ~/.local/bin (no sudo). Every download is checksum-verified.
set -euo pipefail

KUBECTL_VERSION=v1.37.3
K3D_VERSION=v5.9.0
HELM_VERSION=v4.3.2
ARGO_VERSION=v4.1.7
COSIGN_VERSION=v3.1.6
UV_VERSION=0.13.13

BIN="${HOME}/.local/bin"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$BIN"; cd "$TMP"

get() { curl -fsSL --retry 3 -o "$2" "$1"; }
# verify <file> <expected-sha256>
verify() { echo "$2  $1" | sha256sum -c --quiet - || { echo "CHECKSUM FAILED: $1"; exit 1; }; }
# sum_from <checksums-file> <filename>
# (matches "name", "*name" and "dir/name" — e.g. k3d lists files as "_dist/k3d-linux-amd64")
sum_from() { awk -v f="$2" '{n=$2; sub(/^\*/,"",n); sub(/.*\//,"",n)} n==f {print $1; exit}' "$1"; }

echo "kubectl $KUBECTL_VERSION"
get "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" kubectl
verify kubectl "$(curl -fsSL https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl.sha256)"
install -m 0755 kubectl "$BIN/kubectl"

echo "k3d $K3D_VERSION"
get "https://github.com/k3d-io/k3d/releases/download/${K3D_VERSION}/k3d-linux-amd64" k3d-linux-amd64
get "https://github.com/k3d-io/k3d/releases/download/${K3D_VERSION}/checksums.txt" k3d.sums
verify k3d-linux-amd64 "$(sum_from k3d.sums k3d-linux-amd64)"
install -m 0755 k3d-linux-amd64 "$BIN/k3d"

echo "helm $HELM_VERSION"
get "https://get.helm.sh/helm-${HELM_VERSION}-linux-amd64.tar.gz" helm.tgz
verify helm.tgz "$(curl -fsSL https://get.helm.sh/helm-${HELM_VERSION}-linux-amd64.tar.gz.sha256sum | awk '{print $1}')"
tar -xzf helm.tgz linux-amd64/helm && install -m 0755 linux-amd64/helm "$BIN/helm"

echo "argo $ARGO_VERSION"
get "https://github.com/argoproj/argo-workflows/releases/download/${ARGO_VERSION}/argo-linux-amd64.gz" argo-linux-amd64.gz
get "https://github.com/argoproj/argo-workflows/releases/download/${ARGO_VERSION}/argo-workflows-cli-checksums.txt" argo.sums
verify argo-linux-amd64.gz "$(sum_from argo.sums argo-linux-amd64.gz)"
gunzip argo-linux-amd64.gz && install -m 0755 argo-linux-amd64 "$BIN/argo"

echo "cosign $COSIGN_VERSION"
get "https://github.com/sigstore/cosign/releases/download/${COSIGN_VERSION}/cosign-linux-amd64" cosign-linux-amd64
get "https://github.com/sigstore/cosign/releases/download/${COSIGN_VERSION}/cosign_checksums.txt" cosign.sums
verify cosign-linux-amd64 "$(sum_from cosign.sums cosign-linux-amd64)"
install -m 0755 cosign-linux-amd64 "$BIN/cosign"

echo "uv $UV_VERSION"
UVF=uv-x86_64-unknown-linux-gnu.tar.gz
get "https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/${UVF}" "$UVF"
verify "$UVF" "$(curl -fsSL https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/${UVF}.sha256 | awk '{print $1}')"
tar -xzf "$UVF" && install -m 0755 uv-x86_64-unknown-linux-gnu/uv uv-x86_64-unknown-linux-gnu/uvx "$BIN/"

echo "All tools installed to $BIN"
