#!/usr/bin/env bash
# Install the pinned tools into .tools/ and verify every download's SHA-256.
# System-wide tools are not touched. Give tool names to install only those.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
lock="$root/scripts/tools.lock"
dest="$root/.tools"
mkdir -p "$dest/bin" "$dest/versions"

case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) platform=darwin_arm64 ;;
  Linux-x86_64) platform=linux_amd64 ;;
  *) echo "unsupported platform: $(uname -sm)" >&2; exit 1 ;;
esac

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }

install_one() {
  local name=$1 version=$2 want=$3 url=$4 tmp got
  local marker="$dest/versions/$name"
  if [[ -x "$dest/bin/$name" && "$(cat "$marker" 2>/dev/null)" == "$want" ]]; then
    echo "ok       $name $version"; return
  fi
  tmp="$(mktemp -d)"
  curl -fsSL --retry 3 --connect-timeout 10 --max-time 240 -o "$tmp/archive" "$url"
  got="$(sha256 "$tmp/archive")"
  if [[ "$got" != "$want" ]]; then
    echo "CHECKSUM MISMATCH for $name: expected $want, got $got" >&2
    rm -rf "$tmp"; return 1
  fi
  mkdir "$tmp/out"
  case "$url" in
    *.zip) unzip -q "$tmp/archive" -d "$tmp/out" ;;
    *) tar -xzf "$tmp/archive" -C "$tmp/out" ;;
  esac
  install -m 0755 "$tmp/out/$name" "$dest/bin/$name"
  echo "$want" > "$marker"
  rm -rf "$tmp"
  echo "installed $name $version"
}

only=" $* "
pids=()
while read -r name version plat sum url; do
  [[ -z "$name" || "$name" == \#* || "$plat" != "$platform" ]] && continue
  [[ $# -eq 0 || "$only" == *" $name "* ]] || continue
  install_one "$name" "$version" "$sum" "$url" &
  pids+=($!)
done < "$lock"

[[ ${#pids[@]} -gt 0 ]] || { echo "no matching tool" >&2; exit 1; }

status=0
for pid in "${pids[@]}"; do wait "$pid" || status=1; done
exit "$status"
