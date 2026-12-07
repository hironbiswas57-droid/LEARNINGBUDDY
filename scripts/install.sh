#!/usr/bin/env sh
set -eu
repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repo_dir"

command -v python3 >/dev/null 2>&1 || { echo 'Python 3.11+ is required.' >&2; exit 1; }
python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' || { echo 'Python 3.11+ is required.' >&2; exit 1; }
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
if [ -f frontend/package-lock.json ]; then
  command -v npm >/dev/null 2>&1 || { echo 'Node.js 20+ is needed only to rebuild the web interface.' >&2; exit 1; }
  node -e 'process.exit(Number(process.versions.node.split(".")[0]) >= 20 ? 0 : 1)' || { echo 'Node.js 20+ is required to rebuild the web interface.' >&2; exit 1; }
  npm ci --prefix frontend
  npm run build --prefix frontend
fi
export HOST=127.0.0.1
exec .venv/bin/python -m learnmate
