.PHONY: docker-dev docker-down docker-test-down psql migration-new migration-up migration-current migration-history migration-down seed test lint fmt worker-logs web-lint web-typecheck web-build

COMPOSE_DEV := docker compose -f docker/compose.dev.yml
COMPOSE_TEST := docker compose -f docker/compose.test.yml
ALEMBIC := /opt/venv/bin/alembic
PY := /opt/venv/bin/python

docker-dev:
	$(COMPOSE_DEV) up -d --build
docker-down:
	$(COMPOSE_DEV) down
docker-test-down:
	$(COMPOSE_TEST) down
psql:
	$(COMPOSE_DEV) exec postgres-dev sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"'

migration-new:
	$(COMPOSE_DEV) exec api-dev $(ALEMBIC) revision --autogenerate -m "$(message)"
migration-up:
	$(COMPOSE_DEV) exec api-dev $(ALEMBIC) upgrade head
migration-current:
	$(COMPOSE_DEV) exec api-dev $(ALEMBIC) current
migration-history:
	$(COMPOSE_DEV) exec api-dev $(ALEMBIC) history
migration-down:
	$(COMPOSE_DEV) exec api-dev $(ALEMBIC) downgrade $(revision)

seed:
	$(COMPOSE_DEV) exec api-dev $(PY) -m src.infra.db.seed

worker-logs:
	$(COMPOSE_DEV) logs -f worker-dev

test:
	$(COMPOSE_TEST) up -d --wait postgres-test mailpit-test
	$(COMPOSE_TEST) run --rm --build --no-deps api-test $(PY) -m pytest -q
lint:
	$(COMPOSE_DEV) exec api-dev /opt/venv/bin/ruff check src tests
	$(COMPOSE_DEV) exec api-dev /opt/venv/bin/ruff format --check src tests
fmt:
	$(COMPOSE_DEV) exec api-dev /opt/venv/bin/ruff format src tests

web-lint:
	$(COMPOSE_DEV) exec web-dev pnpm lint
web-typecheck:
	$(COMPOSE_DEV) exec web-dev pnpm typecheck
web-build:
	$(COMPOSE_DEV) exec web-dev pnpm build
