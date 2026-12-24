#!/usr/bin/env bash
# Validate, lint and test every module and root with mocked providers.
# No credentials are used and nothing contacts GCP.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
export PATH="$PWD/.tools/bin:$PATH"
export TF_PLUGIN_CACHE_DIR="$PWD/.tools/plugin-cache"
export TF_IN_AUTOMATION=1 CHECKPOINT_DISABLE=1
mkdir -p "$TF_PLUGIN_CACHE_DIR"
unset GOOGLE_APPLICATION_CREDENTIALS GOOGLE_CREDENTIALS GOOGLE_OAUTH_ACCESS_TOKEN || true

terraform fmt -check -recursive modules bootstrap roots

dirs=(bootstrap)
while IFS= read -r versions; do dirs+=("$(dirname "$versions")"); done < <(find modules roots -name versions.tf -not -path "*/.terraform/*" | sort)

# The plugin cache is not safe for concurrent init, so this loop stays sequential.
# Modules are tested with the provider version locked by the bootstrap root.
for dir in "${dirs[@]}"; do
  [[ "$dir" != modules/* ]] || cp bootstrap/.terraform.lock.hcl "$dir/.terraform.lock.hcl"
  terraform -chdir="$dir" init -backend=false -input=false -no-color >/dev/null || {
    echo "FAIL $dir: init"
    exit 1
  }
done

# A test whose mock is missing would call Google with the developer's own login. From here
# on there is no usable login and no way out, so such a test fails instead.
export GOOGLE_OAUTH_ACCESS_TOKEN=not-a-real-token
export HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 NO_PROXY=

logs="$(mktemp -d)"
trap 'rm -rf "$logs"' EXIT
check() {
  terraform -chdir="$1" validate -no-color &&
    terraform -chdir="$1" test -no-color &&
    tflint --chdir="$1" --config="$PWD/.tflint.hcl"
}
# Each test loads the large provider several times. The limit keeps memory use bounded,
# because other checks run beside this one.
limit=6
pids=()
for i in "${!dirs[@]}"; do
  while [[ "$(jobs -rp | wc -l)" -ge $limit ]]; do sleep 0.1; done
  check "${dirs[$i]}" >"$logs/$i" 2>&1 &
  pids+=($!)
done
status=0
for i in "${!dirs[@]}"; do
  if wait "${pids[$i]}"; then
    echo "PASS ${dirs[$i]}: $(grep -E '^Success! [0-9]' "$logs/$i")"
  else
    status=1
    echo "FAIL ${dirs[$i]}"
    cat "$logs/$i"
  fi
done
exit "$status"
