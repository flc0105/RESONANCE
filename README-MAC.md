# RESONANCE v0.1.0 · macOS 本地开发

本包在原 Linux v0.1.0 源码基础上只增加 macOS 开发安装脚本、Python 开发入口和文档；没有修改播放器功能、数据库结构、元数据或歌词规则。Linux 的 setup.sh / start.sh 原样保留。

后续 v0.1.1 认证补丁改用单管理员账号密码登录，详见 README.md。

## 1. 环境

macOS 13.5 支持 Python 3.10+、Node.js 20.19+ 或 22.12+，以及 npm。现有 Python 3.10.11 / Node 20.19.5 / npm 10.8.2 可继续使用，无需升级。可使用你原有的 Homebrew、nvm 或官方安装包；这里不自动安装系统软件。

- Python: https://www.python.org/downloads/macos/
- Node.js 22: https://nodejs.org/en/download/archive/v22

```bash
python3 --version
node --version
npm --version
```

音频完整性检查需要 FLAC CLI。可先执行 `flac --version`，缺少时使用 `brew install flac`，确保启动后端的终端能找到该命令。

## 2. 首次安装（项目根目录）

```bash
unzip resonance-v0.1.0-mac.zip
cd resonance
chmod +x setup-mac.sh
./setup-mac.sh
```

安装脚本创建或复用 `.venv`，安装 Python 与 npm 依赖，创建 `data/`，首次生成 `.env`。不会执行 `npm run build`，不会覆盖已有 `.env` 或音乐数据。首次安装需要 PyPI/npm 网络访问。若要指定解释器，例如已有 python3.12，可用 `PYTHON=python3.12 ./setup-mac.sh`；已有虚拟环境则继续使用它。

## 3. 开发模式（两个终端）

终端 A，在项目根目录：

```bash
source .venv/bin/activate
python3 dev.py
```

终端 B，从项目根目录开始：

```bash
cd frontend
npm run dev -- --port 5174
```

打开 Vite 输出的地址（默认 http://localhost:5173）。Vite 已有 `/api` 代理，转发到 `http://127.0.0.1:8080`，包括音频 Range、封面和歌词请求。开发时浏览器只访问 Vite 端口，不需配置 CORS。后端默认关闭 Secure Cookie 以适配本地 HTTP，保留原有认证与 CSRF 校验。开发服务器默认仅监听回环地址。若 8080 已占用，请先停止其他实例；如改后端端口，需同步修改 `frontend/vite.config.js` 的代理地址。

首次启动终端显示 `Username: admin` 与 `Initial password:`（仅一次）。网页登录后必须先改密码。外部 API Token 独立保留，仅外部脚本需要查看：

```bash
grep '^ADMIN_TOKEN=' .env
```

Vue/CSS 修改由 Vite 热更新；Python 修改后在终端 A 按 Ctrl+C 再运行 `python3 dev.py`。开发入口故意禁用 Flask debugger 和自动重载，避免后台扫描状态重复。停止任一服务按 Ctrl+C。

## 4. 手机同一可信局域网调试（可选）

后端仍使用 `python3 dev.py`，保持仅本机监听。前端改为：

```bash
cd frontend
npm run dev -- --host 0.0.0.0
```

手机打开 `http://Mac的局域网IP:5173`（若 Vite 换端口，以实际输出为准）。必要时允许 macOS 防火墙接收入站连接。仅限可信局域网，不要通过 FRP 或公网直接暴露开发服务器；公网用生产构建及 HTTPS。

## 5. 音乐库映射

设置中添加 Mac 上真实存在的绝对路径，例如 `/Volumes/T7/Music` 与 `/Users/flc/Desktop/Media/Music`（按实际用户名和磁盘路径填写），歌词目录同理。若 macOS 拒绝访问 Desktop 或外置磁盘，请检查终端或 IDE 的“隐私与安全性 → 文件与文件夹”权限。无需默认授予完全磁盘访问权限。原始文件始终只读扫描。

## 6. 生产运行（可选）

如需像 Linux 一样让 Flask 单端口提供前端与 API：停止开发服务器，在项目根目录执行 `./setup.sh` 完成生产构建，再执行 `COOKIE_SECURE=0 ./start.sh` 仅供本地 HTTP 测试。正常 HTTPS 反向代理部署使用 `./start.sh`，不关闭 Secure Cookie。生产模式不要使用 dev.py。

## 验证范围

本次只增加开发启动及安装入口，在 Linux 构建环境做语法、归档和启动配置检查。未在实际 macOS 13.5 上安装或联调；原版测试范围见 TEST-REPORT.md。

## v0.1.8 音质转码

Python 3.10.11 + Node 20.19.5 继续使用，不需要升级。确认 `ffmpeg -version` 和 `ffprobe -version` 可执行。若未安装，可尝试 `brew install ffmpeg`（macOS 13.5 的 Homebrew 支持情况需确认）。不安装也可以用 Original。停止服务、应用补丁后，仍用 `source .venv/bin/activate && python3 dev.py` 启动后端；前端 `npm run dev -- --port 5174`。

### HTTP 离线音乐验证

使用 `cd frontend && npm run build && cd ..` 构建两个入口，按本页生产模式运行 Flask（可信局域网 HTTP 使用 `COOKIE_SECURE=0`）。在相同地址登录、从曲目操作菜单下载音频，再进入下载页切换 Offline。确认生产地址始终为根路径（# 后为内部页面），从该地址添加主屏幕图标；飞行模式下彻底退出并从图标重新打开。设置 → 播放缓存的“更新离线入口”可在联网时刷新并重载应用。根入口响应应包含 `X-Resonance-Offline-Shell: 1` 和 `Cache-Control: private, max-age=31536000, immutable`，登录后也不会出现 `Set-Cookie` 或 `Vary: Cookie`。Vite dev 服务器不提供长期缓存的离线入口。
