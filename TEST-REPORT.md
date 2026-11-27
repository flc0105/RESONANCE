# 0.1.0 test report

Delivery type: source distribution. npm/PyPI access unavailable in build environment; no generated node_modules, frontend/dist, lockfile, or virtualenv. setup.sh generates them on the target host.

- Python core: 7 tests passed using actual synthetic stereo FLAC 24-bit/96 kHz and Mutagen/Pillow/SQLite. Includes original SHA-256 unchanged on incremental and forced scan, ordered repeated FLAC tags, artwork, Unicode search, SQL LIKE escaping, filesystem boundaries, offline restore, playlist CRUD/reorder and same-file two-line LRC matching.
- Flask HTTP API test: supplied but skipped (Flask not installed); checks login, cookie, auth on Range, exact original bytes, CSRF header, playlist persistence, logout and bearer auth. Run after setup with ffmpeg installed.
- JS module and SFC script syntax checks, and Vue 3.5.13 template compile checks: performed locally (see delivery summary). Not equivalent to actual Vite build, router/Pinia integration or browser playback validation.
- Production Vite build and full frontend/backend E2E: blocked by package installation network restrictions. No physical iOS Safari, macOS Chrome, or DAC verification.

## v0.1.1 认证补丁测试

- AuthStore 三项测试通过：首次随机密码、持久化、不重复打印、0600 权限、无明文密码、修改密码与会话 revision 轮换、异常输入。
- 原音乐库与歌词七项测试全部通过。
- Flask API 两项测试已新增/更新（登录、强制改密、Bearer 隔离、旧会话失效、Range、CSRF），因当前环境未安装 Flask 跳过。
- Python 3.10 语法、修改后的 Vue script JavaScript 语法、Shell 语法通过。未完成 Vite 构建、Vue 模板编译或浏览器实际登录联调。
