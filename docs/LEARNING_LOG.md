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
