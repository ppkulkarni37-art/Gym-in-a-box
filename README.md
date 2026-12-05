# GYM-in-a-box

A software-only, laptop-scale replica of a robot-learning MLOps pipeline
(imitation learning / VLA policies), organised by **Purdue-model zones**.
Real cloud services are replaced by small local stand-ins, but the *shape*
(zones, network rules, data and model flows) is the same.

> Status: **Phase 0** — environment and skeleton only. No application logic yet.

## Architecture

```mermaid
flowchart LR
  subgraph CLOUD["Cloud zone (stand-in for Azure) — network: zone-cloud"]
    MINIO[("MinIO<br/>(Azure Blob)")]
    PG[("Postgres")]
    MLF["MLflow<br/>tracking + registry"]
    REG["Container registry<br/>(ACR)"]
    TRAIN["k3d cluster: training<br/>Argo Workflows"]
    MLF --> PG
    MLF --> MINIO
    TRAIN --> MLF
    TRAIN --> REG
  end

  subgraph DMZ["OT DMZ — Purdue L3.5 — zone-cloud + zone-ot-dmz"]
    MIRROR["Registry mirror<br/>(pull-only relay)"]
  end

  subgraph OT["OT — Purdue L3 to L0 — zone-ot-dmz + zone-ot"]
    OPS["k3d cluster: operations<br/>(L3 controller)"]
    EDGE["Edge inference<br/>(L2)"]
    SIM["MuJoCo robot arm<br/>(L1/L0 sim)"]
    OPS --> EDGE --> SIM
  end

  MIRROR -- "pulls" --> REG
  OPS -- "pulls (outbound only)" --> MIRROR
```

**Golden rule:** OT only makes *outbound* connections to the DMZ.
Nothing in the cloud zone may connect directly into OT, and no container joins
both `zone-cloud` and `zone-ot`. See [infra/networks.md](infra/networks.md).

## Repository layout

| Path | Purpose |
|---|---|
| `infra/cloud/` | Docker Compose: MinIO, Postgres, MLflow, registry |
| `infra/dmz/` | Pull-only registry mirror (DMZ) |
| `infra/k8s/training/` | k3d config + Argo Workflows Helm values (cloud) |
| `infra/k8s/operations/` | k3d config for the OT operations cluster |
| `sim/` | MuJoCo robot simulation |
| `data/` | Episode recorder, quality checks, dataset versioning |
| `training/` | Policy training |
| `eval/` | Simulation evaluation gate |
| `edge/` | Edge inference container |
| `controller/` | OT controller service |
| `portal/` | Web UI |
| `tests/smoke/` | One smoke test per component |
| `scripts/` | Install, env generation, cluster and network helpers |
| `docs/LEARNING_LOG.md` | Step-by-step explanations of how this was built |

## Quickstart

```bash
make tools        # install pinned CLI tools into ~/.local/bin (once)
make env          # create .env with random local credentials (once)
make up           # start everything
make status       # what is running, URLs, RAM
make smoke-test   # pass/fail table for every component
make down         # stop (keeps data);  make clean  # stop + delete data
```

Reproducibility check: `make down && make up && make smoke-test`.

## Smoke tests

`make smoke-test` runs `tests/smoke/` (pytest) and prints a pass/fail table.
A `KNOWN GAP` (expected failure, documented below) does not fail the run.

| Component | What is checked |
|---|---|
| minio | buckets exist; 256 KiB upload/download round-trip |
| mlflow | run with param/metric/artifact; artifact lands in MinIO; model registered, alias `@champion`, loaded back and predicts |
| argo | hello-world workflow on `k3d-training` reaches `Succeeded` |
| sim | LeRobot `aloha` (MuJoCo) env, 100 random steps headless (EGL), frame saved to `artifacts/smoke/aloha_frame.png` |
| torch | device (cuda/cpu) and a tiny forward pass |
| cosign | sign + verify a dummy model file offline; tampered file is rejected |
| edge | edge image built → pushed to cloud registry → run on the OT cluster, pulled via `dmz-mirror` |
| zone isolation | OT→DMZ allowed; OT→MLflow/MinIO/registry/internet blocked; cloud→OT and DMZ→OT services blocked; nothing joins both `zone-cloud` and `zone-ot`; DMZ→OT k3s API on the node's DMZ leg = `KNOWN GAP` |

**cosign runs offline on purpose.** cosign v3 records signatures in the *public* Rekor
transparency log by default. The test runs cosign in a container with `--network none` and an
empty signing config (`infra/cosign/offline-signing-config.json`), so nothing can be published.
Keys live in `.secrets/cosign/` (git-ignored); the key password is `COSIGN_PASSWORD` in `.env`.

## Pinned versions

| Tool | Version |
|---|---|
| Docker Engine / Compose | 29.10.0 / v5.5.0 (pre-installed) |
| kubectl | v1.37.3 |
| k3d | v5.9.0 |
| helm | v4.3.2 |
| argo CLI | v4.1.7 |
| cosign | v3.1.6 |
| uv | 0.13.13 |
| k3s (in k3d nodes) | v1.37.3+k3s1 |
| Argo Workflows (Helm chart `argo/argo-workflows` 2.0.20) | v4.1.7 |
| Python | 3.12.13 (pinned via `.python-version`) |

Key Python packages (full list in `uv.lock`):

| Package | Version |
|---|---|
| lerobot (`aloha` extra) / gym-aloha | 0.7.0 / 0.1.5 |
| mujoco / dm-control | 3.8.1 / 1.0.41 |
| torch / torchvision | 2.15.0+cu132 / 0.29.2+cu132 |
| mlflow | 3.18.0 |
| boto3 / minio | 1.44.19 / 7.2.20 |
| rerun-sdk | 0.45.0 |
| pydantic / fastapi / uvicorn | 2.14.4 / 0.165.2 / 0.55.0 |
| pytest / ruff | 9.2.0 / 0.17.6 |

Container images (cloud zone, `infra/cloud/compose.yaml`):

| Service | Image | Memory cap |
|---|---|---|
| MinIO | `pgsty/minio:RELEASE.2026-08-04T00-00-00Z` ¹ | 384 MB |
| MinIO client (bucket init) | `pgsty/mc:RELEASE.2026-11-12T00-00-00Z` | 64 MB |
| Postgres | `postgres:18.7-alpine3.24` | 256 MB |
| MLflow | `gym/mlflow:3.18.0` (built from `ghcr.io/mlflow/mlflow:v3.18.0` + psycopg 3.3.9, boto3) | 640 MB |
| Registry | `registry:3.1.3` | 128 MB |
| Edge stub (`edge/Dockerfile`) | `python:3.12.13-slim-bookworm` | – |
| k3d node `training` (+ Argo) | `rancher/k3s:v1.37.3-k3s1` | 1.5 GB |
| k3d node `operations` | `rancher/k3s:v1.37.3-k3s1` | 1 GB |
| DMZ relays ×2 (`infra/dmz/compose.yaml`) | `registry:3.1.3` in proxy mode | 128 MB each |

¹ Upstream MinIO stopped publishing images in late 2025; `pgsty/minio` is a community-maintained
drop-in fork (same binary, env vars, console and `mc`).

## Ports and UIs

All ports bind to `127.0.0.1` (this laptop only).

| Service | URL | Zone |
|---|---|---|
| MinIO console | http://127.0.0.1:9001 | cloud |
| MinIO S3 API | http://127.0.0.1:9000 | cloud |
| MLflow UI | http://127.0.0.1:5000 | cloud |
| Cloud registry | http://127.0.0.1:5001 | cloud |
| DMZ mirror (relays cloud registry, pull-only) | http://127.0.0.1:5002 | DMZ |
| DMZ hub mirror (relays Docker Hub, pull-only) | internal only: `http://dmz-hub-mirror:5000` | DMZ |
| Argo UI | http://127.0.0.1:2746 | cloud (training cluster) |
| k8s API: training | https://127.0.0.1:6550 | cloud |
| k8s API: operations | `https://<OT node IP>:6443` (e.g. 172.30.2.2), set in kubeconfig by `scripts/k8s.sh` ² | OT |

Credentials are in your local `.env` (never committed).

² `zone-ot` is an internal network, so ports published from it are not reachable. The laptop
acts as admin jump host and reaches the OT API on the node's OT IP. kubectl contexts:
`k3d-training`, `k3d-operations`.

## Resource budget (7 GB laptop)

Measured with everything running: **≈ 2.1 GB** for all containers
(training node + Argo ≈ 1.0 GB, operations node ≈ 0.6 GB, MLflow ≈ 0.35 GB, rest ≈ 0.15 GB).
Every container has a memory limit.
Use `make up-cloud` / `make up-ot` to run only half the stack when RAM is tight.

## Later improvements

Known shortcuts taken for the laptop setup, to fix in a later phase:

1. **Least privilege for MLflow → MinIO.** MLflow currently uses the MinIO root user.
   Create a dedicated MinIO user whose policy only allows the `mlflow-artifacts` bucket.
2. **Postgres password on the command line.** It is part of MLflow's `--backend-store-uri`,
   so it is visible in `docker inspect` / `ps`. Move it into an environment variable
   (e.g. `MLFLOW_BACKEND_STORE_URI`) or a secret file.
3. **The local registry has no authentication.** Anyone who can reach it can push/pull.
   Real Azure Container Registry requires Entra ID / token auth and supports RBAC.
4. **Argo UI has no login** (`authModes: [server]`, plain HTTP). Use `client`/SSO auth and TLS
   in anything shared.
5. **OT→DMZ-only is enforced by convention, not by a firewall.** The operations node is attached
   to `zone-ot-dmz` (to pull images), and k3s listens on all interfaces, so a container on
   `zone-ot-dmz` (e.g. a compromised relay) can reach the OT k3s API (6443) and kubelet (10250)
   on the node's DMZ IP. Auth still applies, but the connection itself should be impossible.
   Fix: nftables/iptables rules (DOCKER-USER chain) allowing only OT-initiated connections
   into the DMZ, and/or bind k3s API/kubelet to the OT IP only. The smoke test reports this as
   `KNOWN GAP`.
6. **The hub mirror relays any Docker Hub image.** Real plants use an allowlist, or push-based
   replication of approved, signed images into the DMZ registry (no open pull-through to the internet).
