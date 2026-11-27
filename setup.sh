#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo 'Install Python 3.10+ first'; exit 1; }
command -v npm >/dev/null || { echo 'Install Node.js 20.19+ or 22.12+ and npm first'; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ required"'
node -e 'const [m,n]=process.versions.node.split(".").map(Number); if(m<20 || m===20&&n<19 || m===22&&n<12 || m===21) {console.error("Node 20.19+ or 22.12+ required");process.exit(1)}'
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
(cd frontend; if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi; npm run build)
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
printf '\nSetup complete. First startup logs the initial admin password; external API token: grep ^ADMIN_TOKEN= .env\nStart locally: ./start.sh\n'
