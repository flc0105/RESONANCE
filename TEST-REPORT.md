# 0.1.0 test report

Delivery type: source distribution. npm/PyPI access unavailable in build environment; no generated node_modules, frontend/dist, lockfile, or virtualenv. setup.sh generates them on the target host.

- Python core: 7 tests passed using actual synthetic stereo FLAC 24-bit/96 kHz and Mutagen/Pillow/SQLite. Includes original SHA-256 unchanged on incremental and forced scan, ordered repeated FLAC tags, artwork, Unicode search, SQL LIKE escaping, filesystem boundaries, offline restore, playlist CRUD/reorder and same-file two-line LRC matching.
- Flask HTTP API test: supplied but skipped (Flask not installed); checks login, cookie, auth on Range, exact original bytes, CSRF header, playlist persistence, logout and bearer auth. Run after setup with ffmpeg installed.
- JS module and SFC script syntax checks, and Vue 3.5.13 template compile checks: performed locally (see delivery summary). Not equivalent to actual Vite build, router/Pinia integration or browser playback validation.
- Production Vite build and full frontend/backend E2E: blocked by package installation network restrictions. No physical iOS Safari, macOS Chrome, or DAC verification.
