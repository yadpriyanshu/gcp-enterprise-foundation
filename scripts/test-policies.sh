#!/usr/bin/env bash
# Policy unit tests, then a check against a genuine Terraform plan of the bootstrap root.
# The plan is made with a dummy token and all traffic sent to a closed local port,
# so nothing can reach GCP. Run test-terraform.sh first: it initializes the root.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
root="$PWD"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

.tools/bin/conftest verify --policy policies --no-color &
unit=$!

env -u GOOGLE_APPLICATION_CREDENTIALS -u GOOGLE_CREDENTIALS \
  HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 NO_PROXY= \
  GOOGLE_OAUTH_ACCESS_TOKEN=dummy CHECKPOINT_DISABLE=1 \
  "$root/.tools/bin/terraform" -chdir=bootstrap plan -input=false -lock=false -no-color \
  -var-file=tests/example.tfvars -out="$work/plan" >"$work/log" 2>&1 || { cat "$work/log"; exit 1; }
"$root/.tools/bin/terraform" -chdir=bootstrap show -json "$work/plan" >"$work/plan.json"

wait "$unit"
uv run --no-sync python scripts/policy_cases.py "$work/plan.json"
