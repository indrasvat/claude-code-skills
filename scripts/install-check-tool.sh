#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

tool=$1
version=$2
destination=$3
case "$(uname -m)" in
  arm64|aarch64) arch=aarch64 ;;
  x86_64|amd64) arch=x86_64 ;;
  *) printf 'Unsupported architecture for %s\n' "$tool" >&2; exit 1 ;;
esac
case "$(uname -s)" in
  Darwin) os=darwin; triple="$arch-apple-darwin" ;;
  Linux) os=linux; triple="$arch-unknown-linux-musl" ;;
  *) printf 'Unsupported OS for %s\n' "$tool" >&2; exit 1 ;;
esac
case "$tool" in
  pixi) repo=prefix-dev/pixi; asset="pixi-$triple.tar.gz" ;;
  shux) repo=indrasvat/shux; asset="shux-$version-$arch-$os.tar.gz" ;;
  shellcheck) repo=koalaman/shellcheck; asset="shellcheck-$version.$os.$arch.tar.gz" ;;
  *) printf 'Unknown check tool: %s\n' "$tool" >&2; exit 1 ;;
esac

key="$version/$asset"
sha=$(awk -v key="$key" '$2 == key {print $1}' scripts/check-tool-sha256.txt)
if [[ -z $sha ]]; then
  printf 'Missing checksum for %s\n' "$key" >&2
  exit 1
fi

mkdir -p "$(dirname "$destination")"
tmp=$(mktemp -d "$destination.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
curl --fail --silent --show-error --location --retry 3 "https://github.com/$repo/releases/download/$key" -o "$tmp/archive"
if command -v sha256sum >/dev/null 2>&1; then
  printf '%s  %s\n' "$sha" "$tmp/archive" | sha256sum -c -
else
  printf '%s  %s\n' "$sha" "$tmp/archive" | shasum -a 256 -c -
fi
tar -xz -f "$tmp/archive" -C "$tmp"
binary=$(find "$tmp" -type f -name "$tool" -print -quit)
test -n "$binary"
chmod 755 "$binary"
mv -f "$binary" "$destination"
