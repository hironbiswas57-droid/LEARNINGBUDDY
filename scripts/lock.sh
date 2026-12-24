#!/usr/bin/env sh
# Rewrites the locked requirement files. Needs uv: https://docs.astral.sh/uv/
set -eu
cd "$(dirname -- "$0")/.."
for name in requirements requirements-hosted requirements-dev requirements-build; do
  uv pip compile --quiet --universal --python-version 3.11 --generate-hashes "$name.in" -o "$name.txt"
done
