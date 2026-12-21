#!/usr/bin/env bash
set -euo pipefail
cd -P "$(dirname "$0")/.."

environment=$1
shift
for tool; do
  if [[ $tool == /* ]]; then
    test "$(command -v "${tool##*/}")" = "$tool"
    continue
  fi
  tool_path=$(command -v "$tool")
  case "$tool_path" in
    "$PWD/.pixi/envs/$environment/bin/"*) ;;
    *) printf '%s resolved outside the pinned environment: %s\n' "$tool" "$tool_path" >&2; exit 1 ;;
  esac
done
printf 'Tool provenance OK (%s)\n' "$environment"
