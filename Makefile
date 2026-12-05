# GYM-in-a-box — one-word commands for the whole stack.
# Run `make` (or `make help`) to see the buttons.

SHELL := /bin/bash
.DEFAULT_GOAL := help

# Load .env (if present) so ports/names are available here and to child commands.
-include .env
export

COMPOSE_CLOUD := docker compose -p gym-cloud --env-file .env -f infra/cloud/compose.yaml
COMPOSE_DMZ   := docker compose -p gym-dmz   --env-file .env -f infra/dmz/compose.yaml

.PHONY: help tools env networks up up-cloud up-dmz up-k8s up-ot down status smoke-test clean

help: ## Show this list
	@grep -hE '^[a-z0-9-]+:.*## ' $(firstword $(MAKEFILE_LIST)) | awk -F':.*## ' '{printf "  make %-12s %s\n", $$1, $$2}'

tools: ## Install pinned CLI tools into ~/.local/bin (no sudo)
	scripts/install-tools.sh

env: .env ## Create .env with random local credentials (if missing)
.env: .env.example
	scripts/gen-env.sh

networks: env ## Create the zone networks (zone-cloud, zone-ot-dmz, zone-ot)
	scripts/networks.sh up

up: networks up-cloud up-dmz up-k8s ## Start everything
	@$(MAKE) --no-print-directory status

up-cloud: networks ## Start cloud zone only (MinIO, Postgres, MLflow, registry)
	$(COMPOSE_CLOUD) up -d --wait

up-dmz: networks ## Start the OT DMZ registry mirror
	$(COMPOSE_DMZ) up -d --wait

up-k8s: networks ## Create both k3d clusters (training + operations) and install Argo
	scripts/k8s.sh up all

up-ot: networks up-dmz ## Start only the OT side (DMZ mirror + operations cluster)
	scripts/k8s.sh up operations

down: ## Stop everything (data volumes are kept)
	-scripts/k8s.sh down all
	-$(COMPOSE_DMZ) down
	-$(COMPOSE_CLOUD) down
	-scripts/networks.sh down

status: ## Show what is running, URLs and RAM use
	scripts/status.sh

smoke-test: ## Run all smoke tests and print a pass/fail table
	uv run python -m tests.smoke.run

clean: down ## Stop everything AND delete data volumes and local artifacts
	-$(COMPOSE_DMZ) down -v
	-$(COMPOSE_CLOUD) down -v
	rm -rf artifacts/
