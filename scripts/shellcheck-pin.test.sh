#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/path" "$tmp/project"
cp "${1:-.}/Makefile" "$tmp/project/"
version=$(awk '$1 == "SHELLCHECK_VERSION" && $2 == ":=" {print $3}' "$tmp/project/Makefile")
mkdir -p "$tmp/project/.local/bin/$version"
printf '#!/bin/sh\nexit 0\n' >"$tmp/project/probe.sh"
printf '#!/bin/sh\nprintf "PATH ShellCheck ran\\n" >&2\nexit 97\n' >"$tmp/path/shellcheck"
printf '#!/bin/sh\nprintf "Pinned ShellCheck ran\\n"\n' >"$tmp/project/.local/bin/$version/shellcheck"
chmod +x "$tmp/path/shellcheck" "$tmp/project/.local/bin/$version/shellcheck"

status=0
out=$(env -u MAKEFLAGS -u MFLAGS PATH="$tmp/path:$PATH" make --no-print-directory -C "$tmp/project" lint 2>&1) || status=$?
printf '%s\n' "$out"
test "$status" -eq 0
case "$out" in
  *"PATH ShellCheck ran"*) exit 1 ;;
  *"Pinned ShellCheck ran"*) ;;
  *) printf 'Pinned ShellCheck was never called\n' >&2; exit 1 ;;
esac
