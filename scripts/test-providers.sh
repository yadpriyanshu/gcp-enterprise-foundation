#!/usr/bin/env bash
# Download the locked provider once, so that pipeline tests can use it without a network.
# This cache is separate from the one in test-terraform.sh, which may run at the same time.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
cache="$PWD/.tools/test-providers"
want="$(shasum -a 256 roots/hierarchy/.terraform.lock.hcl | cut -d' ' -f1)"
[[ "$(cat "$cache/.lock-hash" 2>/dev/null)" == "$want" ]] && exit 0

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$cache"
TF_DATA_DIR="$work" TF_PLUGIN_CACHE_DIR="$cache" CHECKPOINT_DISABLE=1 \
  .tools/bin/terraform -chdir=roots/hierarchy init -backend=false -input=false -lockfile=readonly -no-color >/dev/null
echo "$want" >"$cache/.lock-hash"
