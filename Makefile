.PHONY: check lint types unit semgrep workflows secrets audit mutation flaky push not-on-main fmt up down migrate test-integration coverage test-chaos

SEMGREP := semgrep@1.190.0
ZIZMOR := zizmor@1.33.1
ACTIONLINT := rhysd/actionlint:1.7.12@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667
BETTERLEAKS := ghcr.io/betterleaks/betterleaks:v2.0.3@sha256:71cbc4c4a4e5778ee99f178c0ddd1cfd5c7df2619c95b159fe3514e0dab27cf3
SCAN_SECRETS := docker run --rm --network none -v "$(CURDIR):/repo:ro" -w /repo \
	-e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0=/repo \
	$(BETTERLEAKS) --config .betterleaks.toml

check: lint types unit semgrep workflows secrets audit mutation ## Everything that must be green before a merge

lint: ## Layout, likely bugs, and the import rules between folders
	uv run ruff format --check .
	uv run ruff check .
	uv run lint-imports

types: ## Strict type check
	uv run pyright

unit: ## Tests that need no services
	uv run pytest

semgrep: ## Security patterns in our code
	uvx $(SEMGREP) scan --error --quiet --metrics=off \
		--config p/python --config p/security-audit \
		--config p/github-actions --config p/docker-compose .

# "auditor" also reports unsafe settings that someone wrote on purpose. "medium" leaves out style remarks.
workflows: ## Broken or unsafe settings in the GitHub workflow files
	docker run --rm --network none -v "$(CURDIR):/repo:ro" -w /repo $(ACTIONLINT) -no-color
	uvx $(ZIZMOR) --offline --no-progress --strict-collection --persona auditor --min-severity medium .github

secrets: ## Passwords and keys, in the full history and in files not committed yet
	$(SCAN_SECRETS) config check .betterleaks.toml
	$(SCAN_SECRETS) git . --redact --no-banner
	$(SCAN_SECRETS) $$(ls -d $$(git ls-files -co --exclude-standard) 2>/dev/null) --redact --no-banner

audit: ## Known security holes in the libraries we use
	uv audit --locked --preview-features audit-command

mutation: ## Break core and runtime on purpose, and fail if no test notices
	@if grep -rqE "^ *(async )?def " --include="*.py" src/agentcloud/core src/agentcloud/runtime; then \
		uv run mutmut run && uv run mutmut export-cicd-stats && uv run python scripts/check_mutants.py; \
	else \
		echo "No functions in core or runtime yet, so there is nothing to break."; \
	fi

flaky: ## Each unit test 100 times in random order, to find tests that pass by luck
	uv run pytest --count 100 -q

push: not-on-main secrets ## Look for secrets, then push this branch. CI does the other checks
	git push -u origin HEAD

not-on-main:
	@test "$$(git branch --show-current)" != main || { echo "You are on main. Create a branch first."; exit 1; }

fmt: ## Fix formatting and simple lint errors
	uv run ruff format .
	uv run ruff check --fix .

# Only runs when .env is missing, so it never overwrites your values.
.env:
	sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$$(openssl rand -hex 16)/" \
	    -e "s/^APP_DB_PASSWORD=.*/APP_DB_PASSWORD=$$(openssl rand -hex 16)/" .env.example > .env

up: .env ## Start local services and wait until they are ready
	docker compose up -d --wait
	docker compose exec -T postgres sh -c 'psql -qX -v ON_ERROR_STOP=1 -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"' < scripts/app_login.sql

down: ## Stop local services, keep the data
	docker compose down

migrate: .env ## Run the migrations that this database does not have yet
	docker compose run --rm dbmate migrate

test-integration: .env ## Tests that need `make up`
	uv run --env-file .env pytest tests/integration

coverage: .env ## Lines that no unit or integration test runs. Needs `make up`
	uv run --env-file .env coverage run -m pytest tests/unit tests/integration
	uv run coverage report

test-chaos: ## Tests that kill processes
	uv run pytest tests/chaos
