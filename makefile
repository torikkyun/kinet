.PHONY: docker-dev docker-down docker-test-down psql migration-new migration-up migration-current migration-history migration-down seed seed-demo test lint fmt worker-logs web-lint web-typecheck web-test web-build contract contract-check prod-up prod-down

COMPOSE_DEV := docker compose -f docker/compose.dev.yml
COMPOSE_TEST := docker compose -f docker/compose.test.yml
COMPOSE_PROD := docker compose -f docker/compose.prod.yml
ALEMBIC := /opt/venv/bin/alembic
PY := /opt/venv/bin/python
CONTRACT_FILES := docs/openapi.json apps/web/src/api/schema.gen.ts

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
seed-demo:
	$(COMPOSE_DEV) exec api-dev $(PY) -m src.infra.db.seed_demo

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
web-test:
	$(COMPOSE_DEV) exec web-dev pnpm test
web-build:
	$(COMPOSE_DEV) exec web-dev pnpm build

contract:
	cd apps/api && uv run --frozen --no-dev --isolated python -m src.infra.openapi ../../docs/openapi.json
	cd apps/web && pnpm contract
contract-check:
	$(MAKE) contract
	git diff --exit-code -- $(CONTRACT_FILES)

# If this is interrupted while starting, web/caddy can stay in "Created";
# run `make prod-up` again to finish (Docker will not start them by itself).
prod-up:
	$(COMPOSE_PROD) up -d --build
prod-down:
	$(COMPOSE_PROD) down
