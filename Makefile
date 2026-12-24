SHELL := /bin/bash
.PHONY: tools check python terraform scan scan-workflows scan-trivy scan-secrets scan-checkov

tools: ## Install pinned tools into .tools/
	./scripts/install-tools.sh
	uv sync --frozen --group dev

check: ## Run everything, in parallel
	$(MAKE) -j3 python terraform scan

python: ## Lint, type-check and test foundationctl
	uv sync --frozen --quiet --group dev
	./scripts/test-providers.sh
	uv run --no-sync ruff check orchestrator scripts
	uv run --no-sync ruff format --check orchestrator scripts
	uv run --no-sync mypy
	uv run --no-sync pytest
	uv run --no-sync foundationctl customer validate examples/customers/customer-a.yaml
	uv run --no-sync python -m foundationctl.sources

terraform: ## Test modules, policies and the offline bootstrap plan
	uv sync --frozen --quiet --group dev
	./scripts/test-terraform.sh
	./scripts/test-policies.sh
	uv run --no-sync python scripts/check_policy_schema.py

scan: ## Security scanners, in parallel. Never run these with cloud credentials.
	$(MAKE) -j4 scan-workflows scan-trivy scan-secrets scan-checkov

scan-workflows:
	.tools/bin/actionlint
	.tools/bin/actionlint templates/*/.github/workflows/*.yml

scan-trivy:
	.tools/bin/trivy config --quiet --skip-check-update --exit-code 1 --severity MEDIUM,HIGH,CRITICAL --skip-dirs .tools --skip-dirs .venv --skip-dirs '**/.terraform' .

scan-secrets:
	.tools/bin/trivy fs --quiet --scanners secret --exit-code 1 --skip-dirs .tools --skip-dirs .pytest_cache --skip-dirs .mypy_cache --skip-dirs .venv --skip-dirs '**/.terraform' .

scan-checkov:
	UV_PROJECT_ENVIRONMENT=.tools/scan-venv uv run --frozen --only-group scan checkov --quiet --compact --config-file .checkov.yaml
