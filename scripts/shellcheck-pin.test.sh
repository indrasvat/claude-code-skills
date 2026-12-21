#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/path" "$tmp/project"
cp "${1:-.}/Makefile" "$tmp/project/"
version=$(awk '$1 == "SHELLCHECK_VERSION" && $2 == ":=" {print $3}' "$tmp/project/Makefile")
pixi_version=$(awk '$1 == "PIXI_VERSION" && $2 == ":=" {print $3}' "$tmp/project/Makefile")
shux_version=$(awk '$1 == "SHUX_VERSION" && $2 == ":=" {print $3}' "$tmp/project/Makefile")
bin="$tmp/project/.local/bin"
mkdir -p "$bin/$version" "$bin/$pixi_version" "$bin/$shux_version"
printf '#!/bin/sh\nexit 0\n' >"$tmp/project/probe.sh"
printf '#!/bin/sh\nprintf "PATH ShellCheck ran\\n" >&2\nexit 97\n' >"$tmp/path/shellcheck"
printf '#!/bin/sh\nprintf "Pinned ShellCheck ran\\n"\n' >"$bin/$version/shellcheck"
printf '#!/bin/sh\nexit 0\n' >"$bin/$shux_version/shux"
# shellcheck disable=SC2016 # variables expand when the stub runs
printf '#!/bin/sh\nprintf "Pinned Pixi: %%s\\n" "$*"\nif [ "$4" = evidence ]; then command -v shux && printf "Evidence Python: %%s\\n" "$UV_PYTHON"; fi\n' >"$bin/$pixi_version/pixi"
for tool in node npm python3 uv ffmpeg; do
  # shellcheck disable=SC2016 # variables expand when the stub runs
  printf '#!/bin/sh\nprintf "PATH: %%s\\n" "${0##*/}"\nexit 97\n' >"$tmp/path/$tool"
done
chmod +x "$tmp/path/"* "$bin/$version/shellcheck" "$bin/$pixi_version/pixi" "$bin/$shux_version/shux"

status=0
out=$(env -u MAKEFLAGS -u MFLAGS PATH="$tmp/path:$PATH" make --no-print-directory -C "$tmp/project" lint validate-skills test-browsing test-pr-evidence 2>&1) || status=$?
printf '%s\n' "$out"
test "$status" -eq 0
case "$out" in
  *"PATH ShellCheck ran"*) exit 1 ;;
  *"Pinned ShellCheck ran"*) ;;
  *) printf 'Pinned ShellCheck was never called\n' >&2; exit 1 ;;
esac
for call in 'validation npm ci' 'validation bash scripts/validate-skills.sh' 'browsing python3' 'evidence bash tests/pr-evidence/test.sh'; do
  grep -Fq "Pinned Pixi: run --locked -e $call" <<<"$out" || { printf 'Missing pinned invocation: %s\n' "$call" >&2; exit 1; }
done
grep -Fq "/.local/bin/$shux_version/shux" <<<"$out"
grep -Fq '/project/.pixi/envs/evidence/bin/python3' <<<"$out"
