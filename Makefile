.PHONY: help install dev up down logs rebuild \
        migrate migration downgrade db-history db-current \
        seed seed-local typecheck \
        deploy deploy-config logs-prod url

COMPOSE := docker compose

# Cloud Run deploy settings
GCP_PROJECT := prepa-500805
GCP_REGION  := africa-south1
SERVICE     := khatha-back-end

.DEFAULT_GOAL := help

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# --- Local development ---------------------------------------------------------

install: ## Install dependencies (uv sync)
	uv sync

dev: ## Run the API locally with reload (http://localhost:8000)
	uv run fastapi dev main.py

typecheck: ## Run the pyright type checker
	uv run --with pyright pyright

# --- Docker Compose (local db + api) ------------------------------------------

up: ## Build and start the db + api containers
	$(COMPOSE) up --build

down: ## Stop and remove the containers
	$(COMPOSE) down

logs: ## Tail the api container logs
	$(COMPOSE) logs -f api

rebuild: ## Rebuild images from scratch (no cache) and start
	$(COMPOSE) build --no-cache && $(COMPOSE) up

# --- Database migrations (Alembic) --------------------------------------------

migrate: ## Apply all pending migrations (upgrade head)
	@if $(COMPOSE) ps --status running -q api 2>/dev/null | grep -q .; then \
		$(COMPOSE) exec -T api uv run alembic upgrade head; \
	elif $(COMPOSE) ps --status running -q db 2>/dev/null | grep -q .; then \
		$(COMPOSE) run --rm --no-deps api uv run alembic upgrade head; \
	else \
		uv run alembic upgrade head; \
	fi

migration: ## Autogenerate a migration: make migration m="describe change"
	@test -n "$(m)" || { echo 'Usage: make migration m="describe change"'; exit 1; }
	uv run alembic revision --autogenerate -m "$(m)"

downgrade: ## Roll back the most recent migration
	@if $(COMPOSE) ps --status running -q api 2>/dev/null | grep -q .; then \
		$(COMPOSE) exec -T api uv run alembic downgrade -1; \
	else \
		uv run alembic downgrade -1; \
	fi

db-history: ## Show the migration history
	uv run alembic history

db-current: ## Show the currently applied revision
	@if $(COMPOSE) ps --status running -q api 2>/dev/null | grep -q .; then \
		$(COMPOSE) exec -T api uv run alembic current; \
	else \
		uv run alembic current; \
	fi

# --- Seeding ------------------------------------------------------------------

seed: ## Seed categories, products, admin (auto-detects Compose vs local)
	@if $(COMPOSE) ps --status running -q api 2>/dev/null | grep -q .; then \
		$(COMPOSE) exec -T api uv run env PYTHONPATH=. python scripts/seed.py; \
	else \
		uv run env PYTHONPATH=. python scripts/seed.py; \
	fi

seed-local: ## Seed against DATABASE_URL in .env without Docker
	uv run env PYTHONPATH=. python scripts/seed.py

# --- Cloud Run deploy ---------------------------------------------------------

deploy: ## Deploy latest code (preserves existing env vars + secrets)
	gcloud run deploy $(SERVICE) \
		--source . \
		--project $(GCP_PROJECT) \
		--region $(GCP_REGION)

# Full deploy: ships code AND re-declares all env vars + secret bindings,
# making this Makefile the source of truth for the service config.
# WARNING: --set-* REPLACE the whole set, so anything omitted here is removed
# from the service. Keep this list complete. Secret VALUES stay in Secret
# Manager; only their names appear below (safe to commit).
deploy-config: ## Deploy code + re-declare ALL env vars and secret bindings
	gcloud run deploy $(SERVICE) \
		--source . \
		--project $(GCP_PROJECT) \
		--region $(GCP_REGION) \
		--allow-unauthenticated \
		--set-env-vars "ALGORITHM=HS256,ACCESS_TOKEN_EXPIRE_MINUTES=30,REFRESH_TOKEN_EXPIRE_MINUTES=10080,R2_ACCOUNT_ID=aa6b45f7d76aa51b87cfdffca6f45e2e,R2_BUCKET_NAME=langa-shop,R2_PUBLIC_BASE_URL=https://pub-5dd6abfab0604e0a8ba63e70a80d53db.r2.dev,PUBLIC_FRONTEND_URL=https://langa-shop.vercel.app" \
		--set-secrets "DATABASE_URL=DATABASE_URL:latest,SECRET_KEY=SECRET_KEY:latest,PAYSTACK_SECRET_KEY=PAYSTACK_SECRET_KEY:latest,R2_ACCESS_KEY_ID=R2_ACCESS_KEY_ID:latest,R2_SECRET_ACCESS_KEY=R2_SECRET_ACCESS_KEY:latest"

logs-prod: ## Read recent Cloud Run logs (last 50 lines)
	gcloud run services logs read $(SERVICE) \
		--project $(GCP_PROJECT) --region $(GCP_REGION) --limit 50

url: ## Print the deployed Cloud Run service URL
	@gcloud run services describe $(SERVICE) \
		--project $(GCP_PROJECT) --region $(GCP_REGION) \
		--format "value(status.url)"
