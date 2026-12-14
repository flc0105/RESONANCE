# Resonance · macOS 本地开发

本指南介绍 macOS 上的开发安装、前后端联调与本地音乐库配置。产品功能、数据规范及生产部署见 [README.md](README.md)。

## 环境

需要 Python 3.10+、Node.js 20.19+ 或 22.12+（推荐 LTS）和 npm。可使用 Homebrew、nvm 或官方安装包。

```bash
python3 --version
node --version
npm --version
```

可选音频工具（需要 Homebrew 时）：

```bash
brew install ffmpeg flac
```

启动后端的终端应能找到所需的 `ffmpeg`、`ffprobe` 和 `flac` 可执行程序。现有静态 FFmpeg / FFprobe 也可用于音频探测和转码，无需额外安装 FFmpeg 或 WavPack 共享库。各工具的用途见主文档。

## 安装

在解压后的项目根目录执行：

```bash
chmod +x setup-mac.sh
./setup-mac.sh
```

安装脚本创建或复用 `.venv`、安装 Python 与 npm 依赖，并在首次安装时生成 `.env`。首次安装需访问 PyPI 与 npm registry。创建虚拟环境时可使用 `PYTHON=python3.12 ./setup-mac.sh` 指定解释器。

## 开发模式

终端 A，在项目根目录启动后端：

```bash
source .venv/bin/activate
python3 dev.py
```

终端 B，在项目根目录启动 Vite：

```bash
cd frontend
npm run dev
```

打开 Vite 输出的 URL，默认 `http://localhost:5173`。Vite 将 `/api` 转发至 `127.0.0.1:8080`，包括媒体流、封面及歌词请求。开发服务默认监听回环地址，并使用适合本地 HTTP 的 Cookie 设置。

首次启动时读取后端日志中的 `admin` 初始密码，登录后设置新密码。Vue / CSS 由 Vite 热更新；Python 文件修改后，在终端 A 按 Ctrl+C 并重新运行 `python3 dev.py`。开发入口关闭自动重载，避免重复创建后台扫描及任务状态。

若 8080 已被占用，先停止占用服务；修改后端端口时同步调整 `frontend/vite.config.js` 的 API 代理地址。

### 手机局域网调试

保持后端本机监听，前端使用：

```bash
cd frontend
npm run dev -- --host 0.0.0.0
```

手机访问 `http://Mac局域网IP:5173`，端口以 Vite 输出为准。需要时允许 macOS 防火墙接收入站连接。开发 HTTP 服务仅用于可信局域网；公开访问采用生产构建及 HTTPS。

## 音乐库与权限

设置中添加真实存在的绝对路径，例如 `/Volumes/T7/Music` 或 `/Users/yourname/Music`，歌词目录同样使用实际路径。

若 macOS 拒绝读取 Desktop 或外置磁盘，在「系统设置 → 隐私与安全性 → 文件与文件夹」检查终端或 IDE 的权限。播放与扫描需要读取权限；保存标签、移动文件或保存歌词需要相应写权限。AppleDouble `._*`、`.DS_Store` 及其他点号开头的音乐库路径由统一过滤规则排除。

## 本地生产构建

停止开发服务，在项目根目录执行：

```bash
./setup.sh
COOKIE_SECURE=0 ./start.sh
```

访问 `http://localhost:8080`。HTTPS 部署按主文档配置反向代理，并使用默认 `./start.sh` 启用 Secure Cookie。

生产构建包含 Offline 应用入口。验证手机离线冷启动时，在同一生产根地址登录、下载音乐、切换 Offline 并添加主屏幕图标，再断网重新打开。需要更新时联网使用「设置 → 播放缓存 → 更新离线入口」。
