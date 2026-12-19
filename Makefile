.DEFAULT_GOAL := help
UV := uv
API := $(UV) run --project apps/api
WEB := pnpm --dir apps/web
COMPOSE := docker compose -f infra/compose/docker-compose.yml

.PHONY: help install dev down check lint format types arch test contract \
        openapi check-openapi frontend-check security migrate migrate-down

help:
	@echo "Targets: install dev down check lint format types arch test contract openapi frontend-check security migrate migrate-down"

install:
	$(UV) sync --project apps/api --frozen
	$(WEB) install --frozen-lockfile

dev:
	$(COMPOSE) up -d

down:
	$(COMPOSE) down

check: lint types arch test contract frontend-check security

lint:
	$(API) ruff check apps/api/src apps/api/tests apps/api/migrations
	$(API) ruff format --check apps/api/src apps/api/tests apps/api/migrations
	$(WEB) lint

format:
	$(API) ruff format apps/api/src apps/api/tests apps/api/migrations
	$(WEB) format

types:
	$(API) mypy --strict --config-file apps/api/pyproject.toml apps/api/src/ehospital
	$(WEB) typecheck

arch:
	$(API) lint-imports apps/api/importlinter.ini

test:
	$(API) pytest -q

contract: check-openapi   # 'make openapi' is the explicit regeneration step

openapi:
	$(API) python scripts/export_openapi.py

check-openapi:
	$(API) python scripts/check_openapi.py

frontend-check:
	$(WEB) typecheck
	$(WEB) lint
	$(WEB) exec vitest run

security:
	$(API) bandit -q -r apps/api/src/ehospital
	$(API) pip-audit
	$(WEB) audit

migrate:
	$(API) alembic -c apps/api/alembic.ini upgrade head

migrate-down:
	$(API) alembic -c apps/api/alembic.ini downgrade base
