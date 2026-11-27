"""Local development entry point. Run from the project root: python3 dev.py."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def load_local_env():
    env_file = ROOT / '.env'
    if env_file.is_file():
        # The installer writes literal KEY=value lines; no shell evaluation.
        for line in env_file.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            key, sep, value = line.partition('=')
            if sep and key.strip() in {'ADMIN_TOKEN', 'SESSION_SECRET', 'DATA_DIR', 'CONFIG_FILE', 'HOST', 'PORT', 'COOKIE_SECURE'}:
                os.environ.setdefault(key.strip(), value.strip())

if __name__ == '__main__':
    load_local_env()
    os.environ.setdefault('COOKIE_SECURE', '0')
    from backend.app import create_app
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', '8080'))
    if host not in {'127.0.0.1', 'localhost', '::1'}:
        print('WARNING: development HTTP server; use only on a trusted LAN, never public internet.', flush=True)
    # Disable debugger and auto-reloader to avoid duplicate background scan state.
    create_app().run(host=host, port=port, threaded=True, debug=False, use_reloader=False)
