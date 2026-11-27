#!/usr/bin/env bash
# Install development dependencies without building the frontend.
set -euo pipefail
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null || { echo 'Install Python 3.10+ (3.12 recommended) first'; exit 1; }
command -v node >/dev/null && command -v npm >/dev/null || { echo 'Install Node.js 22 LTS and npm first'; exit 1; }
"$PYTHON" -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ required"'
node -e 'const [m,n]=process.versions.node.split(".").map(Number); if(m<20 || (m===20&&n<19) || m===21 || (m===22&&n<12)) {console.error("Node 20.19+ or 22.12+ required; Node 22 LTS recommended");process.exit(1)}'
if [ ! -x .venv/bin/python ]; then
    "$PYTHON" -m venv .venv
fi
.venv/bin/python -m pip install -r requirements.txt
(cd frontend; if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi)
mkdir -p data
if [ ! -e .env ]; then
    (umask 077; .venv/bin/python - <<'PY' > .env
import secrets
print('ADMIN_TOKEN='+secrets.token_urlsafe(32))
print('SESSION_SECRET='+secrets.token_hex(32))
PY
    )
fi
chmod 600 .env
printf '\nDevelopment setup complete.\nBackend (project root): source .venv/bin/activate && python3 dev.py\nFrontend (another terminal): cd frontend && npm run dev\nOpen http://localhost:5173 (use the URL printed by Vite).\nFirst startup logs the initial admin password; external API token: grep ^ADMIN_TOKEN= .env\n'
