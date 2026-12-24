#!/usr/bin/env bash
# Evaluate Terraform plan JSON against every policy.
# Usage: check-plan.sh <plan.json> <customer.yaml> [exceptions.yaml]
# Exit status: 0 compliant, 1 blocked or could not be evaluated.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ $# -ge 2 ]] || { echo "usage: $0 <plan.json> <customer.yaml> [exceptions.yaml]" >&2; exit 1; }

# An empty file would otherwise give the policies nothing to object to.
[[ -s "$1" ]] || { echo "plan is missing or empty: $1" >&2; exit 1; }

absolute() { echo "$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"; }
plan="$(absolute "$1")"
data=(--data "$root/policies/data" --data "$root/baselines" --data "$(absolute "$2")")
[[ $# -ge 3 ]] && data+=(--data "$(absolute "$3")")

# Conftest reads conftest.toml from the current folder. In a pipeline that is the customer's
# repository, which must not be able to change how policies are evaluated.
cd "$root"

"$root/.tools/bin/conftest" test "$plan" --parser json --policy "$root/policies" \
  --all-namespaces --no-color "${data[@]}" || exit 1
