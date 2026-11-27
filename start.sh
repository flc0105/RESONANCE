#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] && [ -x .venv/bin/python ] && [ -f frontend/dist/index.html ] || { echo 'Run ./setup.sh first'; exit 1; }
set -a
# shellcheck disable=SC1091
source .env
set +a
exec .venv/bin/python -m backend.run
