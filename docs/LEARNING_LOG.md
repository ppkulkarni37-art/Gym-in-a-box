# GYM-in-a-box — Learning Log

A step-by-step record of what we built, why, and how to inspect it yourself.

---

## Step 0 — Inspecting the machine

**What & why**
- Before building anything, check what the laptop can handle.
- Kubernetes clusters, databases and ML libraries all need RAM. The plan has to fit the machine.

**What we found**
- Ubuntu 26.04, 12 CPU threads, **7 GB RAM** (tight), 660 GB free disk.
- NVIDIA GTX 1650 Ti (4 GB video memory). PyTorch can use it for training.
- Docker 29 + Compose already installed. Missing: kubectl, k3d, helm, argo, cosign, uv.

**Decision**
- Keep **two** small Kubernetes clusters (cloud "training" + OT "operations").
- Why not one cluster? Then OT workloads would share a network with the cloud. That breaks
  the main security rule: *cloud must never connect directly into OT*.
- Trim everything (no extra add-ons, memory caps) to fit in ~2 GB.

**Commands to try yourself**
- `free -h` → the `available` column is how much RAM is really free.
- `nvidia-smi` → shows the GPU, its memory, and what is using it.

**Real-world mapping**
- In production, Azure gives you as many machines as you pay for.
- On a laptop we imitate the same *shape* (zones, rules, flows) at a tiny scale.

---

## Step A — Installing the command-line tools

**What & why**
- We need six small programs to control the pieces of the project.
- Each one is a single file. We put them in `~/.local/bin` (your personal tool drawer).
- No `sudo` needed. Nothing changes for other users of the laptop.
- Exact versions are written in `scripts/install-tools.sh` so anyone gets the same setup.

**The tools (with analogies)**

| Tool | What it is | Everyday analogy |
|---|---|---|
| `kubectl` | Talks to a Kubernetes cluster | The remote control for the TV |
| `k3d` | Runs a small Kubernetes cluster inside Docker containers | A model railway: a real train system, table-sized |
| `helm` | Installs apps into Kubernetes from packaged "charts" | An app store for Kubernetes |
| `argo` | Submits and watches Argo Workflows (pipelines of steps) | A recipe card the kitchen follows step by step |
| `cosign` | Signs files and container images, and checks signatures | A wax seal on a letter: proves who sent it and that nobody changed it |
| `uv` | Very fast Python package and environment manager | A personal pantry that stocks exactly the ingredients your recipe lists |

**Key words**
- *Kubernetes (k8s)*: software that runs containers on many machines and restarts them if they crash.
- *Cluster*: a group of machines managed by Kubernetes as one.
- *Checksum (SHA-256)*: a fingerprint of a file. If even one byte changes, the fingerprint changes.

**What the script does**
- `set -euo pipefail` → stop immediately on any error (safety belt).
- `curl -fsSL` → download a file. `-f` fail on errors, `-s` quiet, `-S` still show errors, `-L` follow redirects.
- `sha256sum -c` → compare the downloaded file's fingerprint with the official one.
  If they differ, the script stops. This protects against broken or tampered downloads.
- `install -m 0755` → copy the file into `~/.local/bin` and make it runnable.

**Pinned versions**
- kubectl v1.37.3, k3d v5.9.0, helm v4.3.2, argo v4.1.7, cosign v3.1.6, uv 0.13.13.

**Commands to try yourself**
- `kubectl version --client` → prints the client version.
- `which k3d helm argo cosign uv` → each should point to `/home/pk/.local/bin/...`.

**Real-world mapping**
- `kubectl`/`helm` are used the same way against Azure Kubernetes Service (AKS).
- `argo` drives training pipelines in the cloud training cluster.
- `cosign` matters at the OT border: the factory side should only run models/images
  whose signature it can verify. This is a key safety control between IT and OT.

**What happened when we ran it**
- First run: kubectl installed fine, then the script **stopped** at k3d with `CHECKSUM FAILED`.
- Cause: k3d's checksum list writes file names as `_dist/k3d-linux-amd64` (with a folder prefix).
  Our lookup expected just `k3d-linux-amd64`, found nothing, so verification failed.
- This is the safety belt working: no verified fingerprint → no install.
- Fix: make the lookup ignore any folder prefix. Second run: all six tools verified and installed.

**How to tell it worked**
- Each tool printed its version, matching the pinned list.
- `which <tool>` points into `/home/pk/.local/bin/`.

**Lesson**
- Never "skip the checksum to make it work". Find out *why* it failed.

---

## Step B — Repo skeleton

**What & why**
- Create the empty "building": folders, README, Makefile, settings template.
- One folder per zone and per job, so it is always clear what belongs to cloud, DMZ or OT.
- Nothing runs yet. Services start in Step D.

**Pieces (with analogies)**

| Piece | What it is | Analogy |
|---|---|---|
| `Makefile` | Named shortcuts for long commands (`make up`, `make down`) | A remote with labelled buttons |
| `.env.example` | Every setting, with blanks for secrets. Goes in git. | A blank form |
| `.env` | Real local values and passwords. Git-ignored. | The filled-in form, kept in your drawer |
| `scripts/gen-env.sh` | Fills the form with random passwords | A password generator that never forgets |
| `README.md` | Architecture, ports, how to start | The map on the front door |

**Key words**
- *Port*: a numbered door on a computer. MLflow listens on door 5000, MinIO on 9000, etc.
- *127.0.0.1 (localhost)*: "this computer only". Binding to it means your Wi-Fi neighbours can't connect.
- *Git-ignored*: listed in `.gitignore`, so git pretends the file doesn't exist.

**Commands explained**
- `openssl rand -hex 16` → 16 random bytes shown as 32 hex characters. Used as a password.
- `chmod 600 .env` → only your user may read/write the file (`6` = read+write for owner, `0` = nothing for others).
- `make help` → lists every button, read from the `## comments` in the Makefile.

**What happened**
- `.env` was created with random passwords and permissions `-rw-------`.
- `git status` did **not** list `.env` → the ignore rule works.
- Small bug: `make help` printed "Makefile" instead of target names, and skipped `up-k8s`.
  Cause: grep added the file name to each line, and the pattern didn't allow digits.
  Fixed with `grep -h` (hide file names) and `[a-z0-9-]`.

**Commands to try yourself**
- `make help` → the list of buttons.
- `git check-ignore -v .env` → shows *which* rule in `.gitignore` hides `.env`.

**Real-world mapping**
- In Azure, secrets live in **Azure Key Vault**, not in files. `.env` is our laptop stand-in.
- Same principle: code goes in git, secrets never do.
- Folder split mirrors team/zone ownership: cloud platform team vs. OT/plant team.

---

## Step C — Python environment

**What & why**
- Sim, training and evaluation are Python. They need many libraries (LeRobot, MuJoCo, PyTorch…).
- We install them into one isolated folder, `.venv`, so system Python is untouched.
- `uv.lock` records the exact version + fingerprint of all 178 packages → identical setup anywhere.

**Analogy**
- `pyproject.toml` = shopping list ("LeRobot, any 0.7.x").
- `uv.lock` = the receipt ("LeRobot 0.7.0, this exact file").
- `uv sync` = stock the pantry (`.venv`) to match the receipt exactly.
- *Dependency groups* = labelled boxes (`core`, `sim`, `training`, `dev`).
  Later the small edge container can take only the `core` box, not all of PyTorch.

**Key words**
- *Virtual environment (venv)*: a private Python install for one project.
- *Transitive dependency*: a library your library needs (you never asked for it directly).
- *CUDA*: NVIDIA's toolkit that lets programs run maths on the GPU.
- *Index*: a package "shop". PyPI is the default; PyTorch has its own shop for CUDA builds.

**Choices made**
- Python **3.12** — LeRobot 0.7.0 requires ≥3.12. uv used the system's 3.12.13.
- Sim extra **aloha** (`gym-aloha`, MuJoCo-based). `pusht` is 2D, not MuJoCo.
- PyTorch **2.15.0+cu132** from PyTorch's own index — matches the driver's CUDA 13.2.
- MuJoCo ended up **3.8.1**, not newest 4.1.0: `dm-control` (used by the aloha sim) pins it.
  The resolver picks versions that work *together*, not just the newest.

**Commands explained**
- `uv python pin 3.12` → writes `.python-version` so this folder always uses 3.12.
- `uv lock` → solve the puzzle of compatible versions; write `uv.lock`. No install yet.
- `uv sync` → install exactly what `uv.lock` says into `.venv` (took ~5 min, 7.2 GB).
- `uv run python …` → run Python *inside* `.venv` without "activating" anything.
- `MUJOCO_GL=egl` → tell MuJoCo to draw images on the GPU without a window (headless).

**What happened / how to tell it worked**
- `CUDA available: True`, GPU `GTX 1650 Ti`, capability `sm_75`.
- `sm_75` appears in torch's arch list → this PyTorch build has code for your GPU generation.
- A 64×64 matrix multiply ran on the GPU.

**Commands to try yourself**
- `uv tree --depth 1` → which packages each group pulled in.
- `uv run python -c "import torch; print(torch.cuda.is_available())"` → should print `True`.

**Real-world mapping**
- In the cloud training cluster, the training container image is built from this same `uv.lock`.
  Same versions on the laptop, in CI and in Azure → "works on my machine" problems disappear.
- On real hardware, CUDA versions must match the GPU nodes' drivers (here: cu132 ↔ driver 595).

---

## Side step — Commit vs push (GitHub backup)

**Analogy**
- *Commit* = save a version on your own disk.
- *Push* = upload those versions to a shared drive (GitHub).
- *Remote* = the shared drive's address, nicknamed `origin`.

**SSH key**
- A pair: **private** half stays on the laptop (`~/.ssh/id_ed25519`), **public** half (`.pub`) goes to GitHub.
- First push failed with `Permission denied (publickey)` → GitHub didn't know the public key yet.
- After adding it in GitHub *Settings → SSH and GPG keys*, the push worked.

**Commands explained**
- `git remote add origin <url>` → store the address under the name `origin`.
- `git push -u origin main` → upload branch `main`; `-u` remembers it, so later just `git push`.
- `git ls-files` → lists files git tracks. We checked `.env` and cosign keys are *not* in it.

**Commands to try yourself**
- `git remote -v` → shows the GitHub address.
- `git status -sb` → `## main...origin/main` with nothing after it = laptop and GitHub are in sync.

**Real-world mapping**
- In industry the remote is GitHub / Azure DevOps. Pushes trigger CI pipelines that build
  and test images — later in this project, Argo will play a similar role for training.

---

## Step D1 — Zone networks

**What & why**
- The key safety rule: *cloud must never connect directly into OT*.
- On one laptop, Docker networks are our walls between zones.
- Build the walls first, and **prove** they hold before putting anything behind them.

**Analogy: a factory with three corridors**
- `zone-cloud` = office corridor, has a street door (internet).
- `zone-ot-dmz` = loading dock between office and factory. Goods are handed over here.
- `zone-ot` = factory floor, **no street door**.
- A container can stand in one or two corridors. The DMZ relay stands in office + loading dock.

**Key words**
- *Bridge network*: a virtual network switch inside the laptop. Same bridge → can talk.
  Different bridges → Docker blocks it.
- *`--internal`*: the network has no route to the outside (no internet).
- *Subnet*: a corridor's address range (`172.30.2.x` = OT).
- *DNS name*: on a Docker network, containers find each other by name (`http://t-dmz:8080`).

**Commands explained**
- `docker network create --driver bridge --subnet 172.30.2.0/24 --internal zone-ot`
  → new virtual switch, fixed address range, no internet.
- `docker network connect zone-ot-dmz t-ot` → give an existing container a second "foot" in another corridor.
- `docker exec <container> wget -q -T 3 -O- <url>` → run `wget` inside the container;
  `-q` quiet, `-T 3` give up after 3 s, `-O-` print to screen.

**What happened — 7/7 checks PASS**
- cloud → internet ✅, DMZ → cloud ✅, OT → DMZ ✅.
- OT → cloud (by name *and* by IP) ❌ blocked, OT → internet ❌ blocked, cloud → OT ❌ blocked.
- Surprise 1: a port *published* from an internal-only container is **not** reachable from the laptop.
- Surprise 2: the laptop *can* reach it directly by IP (it has an address on every bridge).
  → In D4, kubectl will reach the OT cluster via its OT IP. The laptop = admin jump host.

**Commands to try yourself**
- `scripts/networks.sh status` → three networks, `internal=true` for the two OT ones.
- `docker network inspect zone-ot` → look at `"Internal": true` and the `Containers` section
  (who is standing in this corridor).

**Real-world mapping**
- Docker networks ≈ Azure VNets/subnets on the cloud side, and VLANs + firewalls in the plant.
- `zone-ot-dmz` ≈ Purdue Level 3.5: two firewalls with the DMZ between them.
- `--internal` ≈ "OT has no internet": everything OT needs must come via the DMZ.
- The admin jump host ≈ a hardened engineering workstation / bastion host used by OT admins.

---

## Step D2 — Cloud services (MinIO, Postgres, MLflow, registry)

**What & why**

| Service | Job here | Analogy | Azure equivalent |
|---|---|---|---|
| MinIO | Stores files: episodes, datasets, model files | Warehouse with labelled shelves (buckets) | Azure Blob Storage |
| Postgres | MLflow's records: runs, params, metrics, model versions | The warehouse logbook | Azure Database for PostgreSQL |
| MLflow | Tracks training runs + model registry (`@champion`) | Lab notebook + trophy cabinet | Azure ML / managed MLflow |
| Registry | Stores container images | Shipping depot for sealed software boxes | Azure Container Registry |

**Tool: Docker Compose**
- One YAML file (`infra/cloud/compose.yaml`) describes all services: image, settings,
  network, memory cap, health check, start order.
- Analogy: an orchestra score — one sheet tells every musician when to come in.

**Key words**
- *Image* = a packaged app (recipe + ingredients). *Container* = a running copy of it.
- *Volume* = a storage folder that survives when the container is deleted (our data lives here).
- *Health check* = a small test Docker runs every few seconds ("are you OK?").
- *`depends_on: condition: service_healthy`* = "don't start me until that one is healthy".
- *One-shot container* (`minio-init`) = runs a job (create buckets) and exits with code 0.
- *OOM kill* = Out Of Memory: the kernel kills a container that goes over its memory cap.
- *Proxied artifacts* (`--serve-artifacts`) = clients send files to MLflow, MLflow puts them
  in MinIO. Clients never need MinIO passwords. Location shows as `mlflow-artifacts:/…`.

**Commands explained**
- `docker compose -p gym-cloud --env-file .env -f infra/cloud/compose.yaml up -d --wait`
  - `-p` project name (prefix of container names), `--env-file` where `${VARS}` come from,
    `-f` which file, `-d` run in background, `--wait` block until all are healthy.
- `docker compose ... config --quiet` → check the file for mistakes without starting anything.
- `docker stats --no-stream` → one snapshot of memory/CPU per container.

**What happened (3 problems, all fixed)**
1. **MinIO images are gone from Docker Hub.** Upstream MinIO stopped publishing images (Oct 2025).
   → Used `pgsty/minio`, a community-maintained drop-in fork (same commands and console).
2. **MLflow crashed: `No module named 'psycopg'`.** SQLAlchemy 2.1 now uses the newer
   psycopg 3 driver for `postgresql://`. We had installed the old `psycopg2`. → Installed `psycopg[binary]`.
3. **MLflow was OOM-killed 5×** (`oom=true`, 640 MB cap). MLflow 3.18 starts extra background
   "job" workers for GenAI features. → Disabled with `MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false`.
   Now ~385 MB. Lesson: read *why* a container restarts (`docker inspect`) before raising limits.

**Result**
- 4 services healthy, 0 restarts. RAM: MLflow ~385 MB, MinIO ~126 MB, Postgres ~43 MB,
  registry ~44 MB → **~600 MB** total.
- Buckets `episodes-raw`, `datasets`, `mlflow-artifacts` exist.
- Postgres has **no** host port (only MLflow may talk to it).

**Commands to try yourself**
- `docker ps --filter label=com.docker.compose.project=gym-cloud` → all `(healthy)`.
- `docker stats --no-stream` → memory per container vs. its limit.
- Open http://127.0.0.1:5000 (MLflow UI) and http://127.0.0.1:9001 (MinIO console;
  user/password are `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` in your `.env`).
- `docker inspect -f '{{.RestartCount}} {{.State.OOMKilled}}' gym-cloud-mlflow-1` → `0 false`.

**Real-world mapping**
- MinIO speaks the S3 API, so code written here works against real object storage with a
  different endpoint/credentials (Azure Blob via an S3 gateway, or swapped to the Azure SDK).
- MLflow + Postgres + Blob is a common self-hosted pattern on Azure (AKS + Azure DB + Blob).
- Images in ACR are what OT eventually pulls — but only through the DMZ (next step).

---

## Step D3 — DMZ relays (Purdue Level 3.5)

**What & why**
- OT has no internet and can't reach the cloud — but it still needs software.
- The DMZ is the only meeting point. Two **pull-only relays** live there:
  - `dmz-mirror` → relays **our** images from the cloud registry.
  - `dmz-hub-mirror` → relays public images from Docker Hub (OT cluster's system images).

**Analogy: a pharmacy counter window**
- OT asks at the window; the pharmacist fetches from the back store (cloud), hands it over,
  and keeps a copy on the shelf for next time (cache).
- You can only take things *out*. Nothing is handed *back* through the window.

**Key words**
- *Proxy mode / pull-through cache*: the registry fetches from an upstream on first request,
  stores a copy, serves it. It refuses pushes by design.
- *Manifest*: the "table of contents" of an image (which layers it has). Fetching it = start of a pull.
- *TTL*: how long a cached copy is trusted before re-checking upstream (24 h / 168 h here).

**Commands explained**
- `REGISTRY_PROXY_REMOTEURL=http://registry:5000` → turns the registry into a relay for that upstream.
- `docker tag busybox:1.37.0 127.0.0.1:5001/gym/demo:0.1` → give an image a new name that
  points at our cloud registry. `docker push` then uploads it there.
- `wget --header "Accept: …" http://dmz-mirror:5000/v2/gym/demo/manifests/0.1`
  → ask the relay for the image's manifest, exactly what `docker pull` does first.
- `curl -X POST …/blobs/uploads/` → the first request of a push. The relay answers `UNSUPPORTED`.

**What happened — 5/5 PASS**
- OT → `dmz-mirror` → our image `gym/demo:0.1` ✅
- OT → `dmz-hub-mirror` → `library/busybox` from Docker Hub ✅
- OT push through the relay ❌ (`UNSUPPORTED`)
- OT → cloud registry directly ❌, OT → MLflow directly ❌
- After the pull, `dmz-mirror`'s catalog shows `gym/demo` → it cached the copy.

**Commands to try yourself**
- `curl -s http://127.0.0.1:5002/v2/_catalog` → which images the DMZ has relayed so far.
- `docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}' dmz-mirror`
  → `zone-cloud zone-ot-dmz` (never `zone-ot`).

**Real-world mapping**
- Real Purdue 3.5 DMZs hold exactly this kind of relay: patch servers, AV update relays,
  registry mirrors (e.g. Harbor replication, ACR connected registry).
- Connections are initiated *from OT outward* to the DMZ; the DMZ never dials into OT.
- Next hardening step in production: OT only accepts images whose **cosign signature**
  verifies — the relay moves bytes, the signature proves they are trustworthy.

---

## Step D4 — Two Kubernetes clusters (training + operations) and Argo

**What & why**
- `training` (cloud zone): Argo Workflows will run training pipelines here.
- `operations` (OT Level 3): will run the controller and edge inference later.
- Two separate clusters on separate zone networks → a problem in one can't spread to the other.

**Analogies**
- *Kubernetes* = a building manager: you hand it a wish list ("keep 1 copy of this app
  running"), it makes it so and restarts what crashes.
- *k3d* = model railway: real Kubernetes (k3s), but each "machine" is a Docker container.
- *Helm* = app store for Kubernetes. *Argo Workflows* = a kitchen that follows recipe cards step by step.

**Key words**
- *Node* = a machine in the cluster (here: one container per cluster).
- *Pod* = the smallest thing Kubernetes runs (usually one container).
- *Namespace* = a folder inside a cluster (Argo lives in `argo`).
- *kubeconfig / context* = your address book of clusters (`--context k3d-training`).
- *NodePort* = a fixed port on the node that forwards to an app (Argo UI: 32746).
- *Default route* = "where to send traffic for unknown destinations". Internal networks have none.
- *flannel* = the part of k3s that builds the pod network between nodes.

**Commands explained**
- `k3d cluster create --config infra/k8s/training/k3d.yaml` → build a cluster from a config file.
- `helm upgrade --install argo-workflows argo/argo-workflows --version 2.0.20 -n argo --create-namespace -f argo-values.yaml --wait`
  → install (or update) the Argo chart, pinned version, my settings, wait until ready.
- `argo submit tests/smoke/argo-hello.yaml --wait` → run a one-step workflow and wait for the result.
- `kubectl config set-cluster k3d-operations --server=https://172.30.2.2:6443` → point kubectl at the OT node's IP.
- `docker network connect zone-ot-dmz k3d-operations-server-0` → give the OT node its DMZ "foot".

**What happened (problems → fixes)**
1. `port-mapping … but loadbalancer is disabled` → k3d needs its small nginx LB for port maps. Kept it (13 MB).
2. `failed to ensure tools node` → caused by `disableImageVolume`. Removed that option.
3. OT node: *"Node address auto-detection requires default route"* → internal network, no default route.
   Fix: tell k3s its IP (`node-ip`) explicitly.
4. k3d's `files:` copied my startup script **without the executable bit** → node crash-looped.
   Fix: bind-mount the script instead (mounts keep file permissions).
5. Still crash-looping: *"flannel … unable to find default route"* → also set `flannel-iface`.
   Lesson: read the logs (`docker logs`, `--no-rollback`) instead of guessing.
6. `make status` missed containers: two `--filter label=` flags are AND-ed. Fixed with separate calls.

**Result**
- `make down` removes everything; `make up` rebuilds it all in **~2 min**.
- training: Argo server + controller Running; hello-world workflow **Succeeded**.
- operations: Ready at `172.30.2.2`; all its system images came **via the DMZ hub relay**
  (catalog grew to `rancher/mirrored-pause`, `coredns`, `local-path-provisioner`, `klipper-helm`).
- OT node → internet: blocked. OT node → MLflow: blocked.
- RAM, all containers: **~2.1 GB** (training ~1.0 GB, operations ~0.6 GB, MLflow ~0.35 GB).

**Commands to try yourself**
- `make status` → zones, containers, clusters, URLs, memory on one page.
- `kubectl --context k3d-operations get pods -A` → OT system pods, all Running.
- `argo --context k3d-training -n argo list` → your workflows and their status.
- Open http://127.0.0.1:2746 → Argo UI, find the `smoke-hello-…` workflow.

**Real-world mapping**
- `training` ≈ an AKS cluster (often with GPU node pools) running Argo/Kubeflow pipelines.
- `operations` ≈ an on-prem Kubernetes at Purdue Level 3 (e.g. k3s/RKE2 on plant servers),
  administered from a jump host, with **no internet**, pulling images only from the DMZ.
- Setting node IP/interface explicitly is common on real air-gapped plant clusters too.

---

## Step E — Smoke tests (`make smoke-test`)

**What & why**
- A *smoke test* = "switch it on and check nothing catches fire". Not deep testing — just proof
  that every component starts and does its most basic job.
- One test file per component in `tests/smoke/`, run by **pytest**. `tests/smoke/run.py`
  collects the results and prints a pass/fail table.
- Analogy: the pre-flight checklist a pilot walks through before every take-off.

**Key words**
- *pytest*: Python's standard test runner. A function named `test_…` that doesn't raise = pass.
- *Fixture*: shared setup a test asks for by name (e.g. `env` loads `.env`).
- *xfail* ("expected failure"): a test we *know* fails today. Shown as **KNOWN GAP**, doesn't fail the run.
- *Digest* (`sha256:…`): the fingerprint of an exact image. Tags can move; digests can't.
- *EGL*: a way to draw 3D images on the GPU without a window (headless).
- *Transparency log (Rekor)*: a public, append-only list of signatures, so anyone can audit them.

**What each test proves**

| Component | Proof |
|---|---|
| minio | buckets exist; 256 KiB up/down, bytes identical |
| mlflow | param + metric in Postgres; artifact physically in MinIO; model registered, `@champion`, loads and predicts |
| argo | hello-world workflow `Succeeded` on the training cluster |
| sim | LeRobot ALOHA (MuJoCo) env, 100 steps headless, real frame saved |
| torch | runs on `cuda` (GTX 1650 Ti) |
| cosign | sign + verify offline; tampered file rejected |
| edge | image travels cloud registry → DMZ relay → OT pod (the real supply chain) |
| zone isolation | 9 allowed/blocked checks + topology rule; 1 KNOWN GAP |

**What happened (problems → fixes)**
1. **I accidentally published to the public Rekor log.** While trying cosign v3, `sign-blob --yes`
   uploaded one entry (hash of a scratch "hello" file + a throwaway public key; no personal data).
   cosign v3 uploads by default, and `--yes` auto-accepted. Rekor is append-only → can't be deleted.
   Fix: cosign now runs in a container with `--network none` + an empty signing config, and the
   test asserts the bundle has **0** log entries. Lesson: test unfamiliar tools *offline first*.
2. A safety check blocked a command mixing `sh -c` and `docker rm`. Rewrote it: test containers
   use `--rm` and are cleaned up with `docker stop`.
3. Docker couldn't see the scratchpad folder (sandboxed) → used git-ignored `.secrets/` instead.
4. ALOHA's action space is unbounded (−∞…+∞) → random actions would explode the sim.
   Used small random joint targets (±0.3).
5. Argo test: `argo submit --wait -o json` prints the workflow *as submitted* (no `phase` yet).
   Fixed by reading the final state with `argo get`.
6. Reverse-direction check (DMZ → OT): the OT k3s API **is** reachable on the node's DMZ IP.
   Reported as KNOWN GAP (README "Later improvements" #5), not fixed yet.

**Result**
- `make down && make up && make smoke-test` from scratch: **21 pass, 1 known gap**, ~2 min 50 s.
- `make smoke-test` alone: ~30 s.

**Commands to try yourself**
- `make smoke-test` → the table. Yellow `KNOWN GAP` is expected.
- `uv run pytest tests/smoke/test_05_torch.py -v` → run just one test file, verbosely.
- Open `artifacts/smoke/aloha_frame.png` → the robot frame from the sim test.
- `curl -s http://127.0.0.1:5002/v2/_catalog` → `gym/edge` appears: it passed through the DMZ.

**Real-world mapping**
- Smoke tests run after every deploy (CI/CD) in real platforms, before anyone trusts the system.
- The edge test is the GYM model-delivery path in miniature: build in cloud → registry →
  DMZ relay → OT cluster → runs on the cell. Next: only run it if its cosign signature verifies.
- In production, cosign signs with keys in Azure Key Vault (`azurekms://…`), and whether to use a
  public or private transparency log is a deliberate decision, not a default.
