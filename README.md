# RESONANCE 0.1.8 · Personal Music Archive

单管理员本地音乐 Web Player。Vue 3 / Vite / Vue Router / Pinia / Lucide / 原生 CSS；Flask / SQLite / Mutagen / Pillow / Waitress。没有 Element Plus、Tailwind、UI 框架、Redis、Docker 运行时或外部 CDN。Dark / Light / System 共用同一套组件。基于之前确认的静态原型的 CSS 与布局，使用实际音乐数据代替演示内容。

艺术家页默认使用现有专辑封面。右键头像可上传 JPEG、PNG 或 WebP（最多 150 MiB、1 亿像素）、下载原图或删除自定义头像。原图按 SHA-256 保存在 `DATA_DIR/artist-artwork/`，展示图复用 640px JPEG 压缩逻辑；SQLite 的 Artist Identity 统一保存稳定 ID、展示名称、头像引用和置顶状态。替换或删除时清理不再被引用的原图和展示图，共用图片保留到最后一个引用删除。备份整个 `DATA_DIR` 即可保留头像；不修改音乐文件或原始标签。 右键头像也可置顶或取消置顶；置顶艺术家优先显示，组内按展示名称排序，头像右下角显示星标。修改或删除头像不影响置顶。启用 Apple Music Artist Artwork 扩展后，右键头像可搜索艺术家或输入 Apple Music 艺术家／专辑 URL、带明确尺寸的 Apple CDN URL，选择并预览后获取 PNG；未选择候选时不展示空图片占位，预览保持图片比例。目录 API 声明尺寸用于完整图像下载；直接 CDN URL 使用其指定尺寸，原生尺寸未知。公开页面无声明尺寸时仅预览。完整 PNG 响应按原始字节保存，下载或校验失败保留旧头像。默认 JP，可选择其他地区；可选 `AM_DEVELOPER_TOKEN` 环境变量，否则从 Apple Music Web 获取 Token，并在目录搜索不可用时尝试公开搜索。

在线播放页的封面可在专辑封面与关联 Artist Identity 的自定义头像之间点击切换。有多位关联艺术家时，使用 ID 最小且有可用自定义头像的身份；默认头像不启用切换。切歌或离开封面页恢复专辑封面，歌词页、背景及播放器其他封面保持原样。

在设置的「艺术家归类」中维护自定义分隔符、受保护名称和别名与归并。真实多值 ARTIST 分别解析，分隔符按原样匹配（包括空格），保护名称在完整名称边界优先保留，别名归到最终名称。同一曲目在同一身份下只计一次。规则保存后使用 SQLite 已有原始标签重建曲目关联，Artist 列表、统计和筛选直接查询关联索引。归并保留目标身份，置顶取两方的并集，头像优先使用目标头像；暂时没有曲目的身份保留个人设置。播放器署名、原始标签、专辑归类及同曲匹配仍使用原始元数据。

## 内置扩展（Extensions）

在线曲目列表的「更多操作」菜单提供注册的扩展入口。Demo · 曲目信息打开独立对话框，通过后端读取所选曲目的标题、艺术家、专辑、音频规格、时长和 ID。 同一菜单的「Demo · 曲目信息页面」通过通用扩展页面路由进入独立页面，复用原曲目信息组件，仅传递所选 Track ID，不改变播放状态。桌面侧栏与手机「更多」中的 EXTENSIONS 分组提供「Demo · 目录库」，无需上下文，读取已配置的音乐库名称、路径、在线状态和一级子目录，支持刷新，不递归、不修改文件。扩展页面由前端 Registry 声明，并由后端可用 ID 过滤，在线认证后按需加载。设置中的「插件管理」列出内置扩展并支持启停，状态标签显示已启用、已停用或停用中。启停即时生效：停用阻止新的扩展调用，等待在途调用结束并取消后台任务，释放服务，隐藏前端入口及卸载组件；启用创建新的服务并恢复入口。后端启动时仅创建已启用的扩展服务。

专辑详情与文件目录的三点菜单提供「音频完整性检查」。专辑按完整 Album ID 选择；目录包含子目录。检查范围为曲库中标记可用的已索引曲目，不遍历未索引的附属文件。FLAC 使用现有原生文件头读取，随后每批最多 64 个文件执行一次 `flac -t`，在同一次解码中完成音频帧和 STREAMINFO PCM MD5 校验。缺失 MD5、文件不可读、扫描中被修改及工具不可用均单独标记，非 FLAC 跳过。检查报告随 FLAC 输出更新已完成曲目进度和通过/失败/待确认/跳过统计，并提供逐曲目结果、清理终端进度控制字符后的诊断详情与页码导航。检查窗口按内容自然调整高度，达到视口高度上限后，常规窗口中仅结果列表滚动，矮窗口中内容区统一滚动，标题和关闭按钮保持可见。整个批次成功退出时，缺少单曲成功输出的项目仍可根据退出状态确认；失败批次中没有明确单曲结果的项目标记为待确认。单服务实例同时运行一项完整性检查；停止或关闭 Dialog 请求取消，失去客户端报告请求超过两分钟时停止。报告仅保留在当前服务内存中，检查过程不修改原文件或曲库。

完整性检查需要服务进程 PATH 中存在 FLAC CLI（macOS 可使用 `brew install flac`；Linux 使用系统包管理器安装）。缺少 CLI 时仍检查文件头，音频帧与 PCM 标记为未确认。

专辑与目录三点菜单另有独立「mora 标准标签检查」。以原始 UUID 标记值 `10006001` 识别适用曲目，其余音源跳过。检查维度为标签结构（严格匹配两套完整22字段有序模板）、Padding 长度（40字节或基数8244、8258、8288、8302加 `18 × floor((total_samples-1)/(10 × sample_rate))`）和完整块布局（`0 → 4 → 6 → 1`）。任意确定的规范违规记为失败；无法读取或确定长度时记为待确认。标签数量、缺失、额外及顺序差异显示在标签结构详情中。扫描仅读取原生 Metadata 块头、STREAMINFO 和 Vorbis Comment，跳过图片及其他载荷；无需 FLAC CLI。与 FLAC Manager 的 Structure Validation 共用规范，与音频完整性检查分别注册、分别运行，共用报告布局、分页和扫描生命周期。 两种报告均支持曲名、文件名的模糊搜索，按当前结果筛选范围匹配所有已检查曲目后分页；总体检查进度与统计保持完整范围。

扩展代码分别放在 `backend/extensions/` 与 `frontend/src/extensions/`，在两端注册表中使用相同的扩展 ID。后端 Registry 按启用配置创建服务，各服务声明允许调用的操作和关闭生命周期。插件业务统一通过 `POST /api/extensions/dispatch` 调用，JSON 请求为 `{extension, action, params}`，成功返回 `{ok: true, data}`，失败保留 HTTP 错误状态及 `{ok: false, error}`。停用或不存在的插件及未注册操作返回 404。分发器仅在查询服务和记录在途调用时持锁，具体操作及任务由插件管理。`GET /api/extensions` 返回当前可用 ID；插件管理通过 `/api/extensions/manage` 读取完整列表（`id`、`enabled`、`state`），通过 `PUT /api/extensions/manage/<id>` 保存 `{enabled: boolean}`，配置独立存放于应用数据目录的 `extensions.json`。前端按两端注册交集向 `track.actions`、`album.actions`、`folder.actions` 和 `artist.actions` 挂载点贡献菜单项，公共对话框宿主分别传入曲目 `{ trackId }`、专辑 `{ albumId, name }`、目录 `{ rootId, path, name }` 或艺术家 `{ artistId, name }`，扩展负责自己的界面及请求。移除扩展时取消两端注册、删除对应模块并重新构建和启动服务。扩展与现有播放器共用鉴权、曲库服务和 UI 组件；离线 workspace 不加载扩展入口。

## 安装与运行（Linux）

要求 Python 3.10+、venv、Node.js 20.19+ 或 22.12+（建议 LTS）、npm、unzip；首次安装需能访问 PyPI / npm registry。Original 播放不需要 FFmpeg；其他音质档位需要系统可执行的 FFmpeg 和 FFprobe。

```bash
unzip resonance-v0.1.0.zip
cd resonance
chmod +x setup.sh start.sh
./setup.sh
# 仅外部 API 客户端需要 Token；网页登录密码首次启动打印
grep '^ADMIN_TOKEN=' .env
```

### 公网部署（推荐，同源 HTTPS，不需要 VPN）

`./start.sh` 默认监听 `127.0.0.1:8080`、Cookie Secure 开启。使用已有 HTTPS 反向代理，将整个站点转发到这个地址。若已有 Caddy，配置示例：

```caddyfile
music.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

把域名换成自己的、正确解析 DNS，允许 Caddy 的 HTTPS 端口，浏览器访问 `https://music.example.com`。无需独立 Vite 服务。反代不得剥除 Range / If-Range 响应请求头。使用一个 Waitress 进程，内部 12 个线程；扫描状态保存在进程内，不能随意启动多个应用实例共享同一个数据库。可使用 `nohup ./start.sh > resonance.log 2>&1 &`，或自行配置 systemd。不要用 root 用户运行，音乐目录只给应用用户读取权限。

### 仅在可信局域网的临时预览

```bash
HOST=0.0.0.0 PORT=8080 COOKIE_SECURE=0 ./start.sh
```

在手机访问 `http://服务器内网IP:8080`。不加 TLS 会明文传输管理员密码、API Token、认证 Cookie 和文件内容，**不能在开放公网使用此方式**。结束按 Ctrl+C。

## 初次使用

1. 启动后端时查看首次启动日志中的 `Username: admin` 和 `Initial password:`。首次登录必须输入旧密码并设置至少 8 个字符的新密码，之后才能使用音乐库。密码使用带随机盐的 PBKDF2-SHA256（600,000 次迭代）存入独立的 `data/auth.sqlite3`（权限 0600）。没有注册或多用户。Web 使用 HttpOnly、SameSite=Strict 的 Flask Session Cookie（默认 30 天），媒体原生 Range 请求不需要 Token。`.env` 中的 `ADMIN_TOKEN` 仅供外部脚本通过 `Authorization: Bearer <token>` 使用，不会建立 Web Session。修改密码后旧浏览器会话失效，外部 API Token 不变；修改密码可在设置完成。
2. 设置 → 添加音乐目录，填写服务端绝对路径，例如 `/mnt/music`，可以多个不重叠的根目录。USB/NAS/SMB/NFS 挂载由 Linux 管理，播放器不负责远程挂载，也不访问手机本地文件。仅播放时可使用只读挂载；使用 FLAC Manager 保存时需要目标文件及目录的写权限。
3. 设置 → 同步歌词：勾选同目录同名 LRC，填写可选独立目录，选择优先级。
4. 保存并扫描；扫描在后台线程运行，页面可随时切换。扫描完成后专辑、曲目、目录和来源分类更新。外部文件变化后手动增量扫描；如封面 sidecar 修改但音频文件时间没变化，执行完整重扫。
5. 在专辑或目录点击播放。底部播放器始终存在，进度拖动、暂停、切歌、队列、随机、循环、桌面音量、Media Session（系统支持时）均已实现。单曲行的 `···` 菜单可查看信息、加入队列或歌单。歌单可创建、重命名、删除、增删曲目、上下移动；歌单详情的播放按钮旁三点菜单提供加入队列、缓存、编辑及删除操作；专辑详情的播放按钮旁三点菜单提供加入队列、加入歌单、缓存和管理 FLAC。专辑曲目筛选与排序使用曲目列表标题旁的筛选菜单。可用曲目的书本图标用于查找其他同艺术家、同曲名版本，离线索引记录可通过更多菜单查找可用版本。

## 第一版的约定

- Original：Flask `send_file(..., conditional=True)` 提供原始 FLAC / AAC / MP3 等音频文件，浏览器原生解码。实际支持取决于浏览器；24-bit/96kHz FLAC 不表示最终 DAC 输出 bit-perfect。其他音质可按需转码至独立临时缓存，Signal Path 展示实际媒体规格；不升采样。
- 扫描和播放不会写入原音频，不自动补标签。显式 FLAC Manager Save 是唯一原音频写入入口；在线歌词仅在手动确认保存后写入配置的独立歌词目录。常规播放页面原始标签只读展示；FLAC Vorbis Comment 列表保持原有大小写、顺序及重复字段。 曲目信息的基础元数据使用中文字段，日期按 DATE、RELEASEDATE、YEAR、ORIGINALDATE、ORIGINALYEAR 等标签及其常用别名回退，保留完整日期。FLAC 曲目信息按需读取 STREAMINFO 中存储的音频 MD5 和 Vorbis Comment 厂商字符串；实际音频校验仍在 FLAC Manager 中执行。MP4/ID3 的只读提取只是首版通用适配，尚未逐格式完整覆盖所有原始块。
- 专辑以根目录 ID + albumartist + album + date + 来源 + 已有发行 ID 归类，**不要求特殊文件夹命名**；无专辑字段的音频按单曲展示。不同发行版如果所有这些字段完全相同，可能归在同一张专辑，这是第一版保守的待完善点。来源识别优先使用 mora / OTOTOY / Qobuz 的原始平台字段，其次从最近的上级目录取第一个非空 `[...]` 标记作为来源，保留原文（例如 AMZ、QBZ），没有标记时显示 Unknown；不把推断写回音乐文件。
- 路径基于根目录 ID 与相对路径索引。扫描跳过符号链接；目录访问检查根路径边界；离线或移除文件保留索引和歌单引用、标记 unavailable，重新挂载并扫描可恢复。移动/改名后视为新 ID，暂未做跨路径跟踪。数据库索引可重建，但歌单、歌词校准和配置不可从音频重建，必须备份。
- 歌词只读取一个 LRC 文件：相邻两行时间戳相同且非空则第二行作为译文。不拆分 `.zh.lrc` / `.en.lrc`。支持 UTF-8 BOM、UTF-16 BOM、毫秒/百分秒/十分秒、重复时间戳、`[offset:...]`（本实现将 offset 加到时间戳），原文空行、点击跳转、跟随滚动、译文开关和按曲目保存的时间偏移。在线模式的偏移保存在 SQLite，正值提前、负值延迟，调回零即清除校准；与 LRC 自带 offset 独立，不修改 LRC 或原音频。独立目录只做 `ARTIST - TITLE.lrc` 精确匹配（Unicode NFC、大小写容错；歧义不自动猜测），暂不做非法字符替换或递归独立目录搜索。具体解析和文件名规范待原工具源码对齐。
- 音乐库列表按页查询；点播放结果/播放整专辑/目录会收集所有对应在线曲目，单行播放则以当前已加载列表建立队列。歌单保存在 SQLite，播放队列和进度目前只保留在当前页面生命周期，主题与音量偏好存在本地浏览器。锁屏行为、后台连续切歌、Safari 实际音频输出需真机验证。
- UI 的中文标签与英语术语混用，依照原型。无需额外组件库；基础按钮、封面、目录树、曲目表格、进度条和播放控制为独立 Vue 组件。当前排序使用上下按钮，拖拽、完善键盘菜单和虚拟列表可按需迭代。

## 数据位置和更新

默认 `.env`（管理员 token 和会话密钥）、`data/auth.sqlite3`（管理员凭据）、`data/config.json`、`data/library.sqlite3`、`data/artwork/`。`DATA_DIR`、`CONFIG_FILE`、`HOST`、`PORT`、`COOKIE_SECURE` 可通过环境变量覆盖。也可以复制 `config.example.json` 为 `data/config.json` 后修改；建议由界面保存，切勿把数据目录放进音乐目录。`frontend/dist` 由 Vite 构建，Flask 同源提供静态页面及 API。

后续增量 ZIP 只覆盖明确列出的源码，停止服务、备份 `.env` 和整个 `data/`（SQLite WAL 文件也包含在内，最好停止服务后再备份）、解压覆盖、重新运行 `./setup.sh` 构建前端，再启动。setup 不会重建已有 `.env`。数据库当前 schema version 1，升级时应写迁移而非删除数据库。建议保存部署时生成的 `frontend/package-lock.json`，首次生成后 setup 使用 `npm ci`。当前包未生成 lockfile / dist，因为交付环境不能联网安装依赖。

## API

认证 `/api/login`、`/api/logout`、`/api/session`、`/api/password`（POST）；设置 `/api/settings` GET/PUT；扫描 `/api/scan` GET/POST；`/api/stats`；`/api/albums`、`/api/tracks`、`/api/artists`（返回身份 ID）、`/api/sources`、`/api/folders/<root>`；`/api/tracks/<id>`；`/api/stream/<id>`（Range）；`/api/artwork/<hash>`、`/api/lyrics/<id>`；`/api/playlists` GET/POST，`/api/playlists/<id>` GET/PATCH/DELETE，`/items` POST、`/items/<item_id>` DELETE、`/order` PUT。浏览器非 GET 请求需 `X-Resonance-Request: 1`，用于同源 CSRF 防护；仅外部业务 API 的 Bearer 请求不需要该标头；登录、改密、退出始终使用浏览器认证流程。所有库和媒体 API 都要求认证。艺术家曲目筛选使用 `/api/tracks?artist_id=<id>`，置顶使用 `/api/artists/<id>/pin`（PUT，`pinned`），头像使用 `/api/artists/<id>/avatar`（GET/POST/DELETE）。

## 测试与交付边界

```bash
# 需要 ffmpeg；会在临时目录生成 FLAC，不会触碰你的音乐库
.venv/bin/python -m unittest discover -s tests -v
```

交付环境已运行 Python 核心测试：实际 24/96 FLAC、标签重复顺序、内嵌封面、扫描前后原始文件 SHA-256、搜索、目录防越界、离线恢复、双行歌词、歌单持久化。Flask API 测试也包含在包中，但本次环境缺少 Flask 且无法联网安装，因此该项跳过。Vue 单文件组件的模板使用环境现有 Vue 3.5.13 编译器检查，JS/Python 语法检查通过；没有在本环境完成 npm build、真实 API 与 Vue 全链路联调或 iOS Safari 真机测试。首次部署请运行上述测试并试播一首真实 FLAC。具体结果见 TEST-REPORT.md。

## 预留下一阶段

完整 FLACTagEditor 原样迁移（以用户实际代码和测试样本为基准）、来源字段及目录规范适配、精确 LRC 旧规则对齐、更完善的 DAC 可获取信息、播放状态持久化、自动目录监听和性能优化。现在不实现任何原始元数据写入 API。

### v0.1.1 认证补丁

从 v0.1.0（Mac/Linux）停止服务后覆盖补丁即可，依赖未变。保留 `.env`、原 `data/` 和 `frontend/package-lock.json`；新建 `data/auth.sqlite3`，旧 Token 登录 Cookie 自动失效。开发环境重启 `python3 dev.py` 和 Vite；生产环境执行 `cd frontend && npm run build` 后重启 `./start.sh`。首次密码只打印一次，请保留在私人启动日志中，建议使用 `umask 077` 限制日志权限，改密后可删除包含初始密码的旧日志。若忘记密码，在停止服务并备份 `data/` 后，将 `data/auth.sqlite3` 移到受保护的其他位置，再启动生成新密码（原会话失效；不影响音乐索引、歌单或 API Token）。若配置了 `DATA_DIR`，使用实际目录。不要删除 `data/library.sqlite3`。

### v0.1.2 · 路由、曲目上下文与 UI 优化

基于 v0.1.1 的增量补丁，无新增依赖、无数据库迁移。停止服务后应用，开发模式重启前后端；生产模式重新运行 `npm run build` 后重启服务。保留现有 Vite 端口配置与 `.env`、`data/`、lockfile。

- Vue Router History 模式：`/albums`、`/folders`、`/info?id=...` 等路径可直接打开及刷新；旧 `/#/...` 入口会迁移。Flask 返回 SPA 入口，缺失的静态文件与 API 保持 404（API 未认证时仍为 401）。反向代理应将页面和 `/api` 均转发至 Flask。
- 从列表检查某首曲目时，播放详情右上角的四个切换图标保留该曲目 ID，不隐式改变当前播放或队列。未播放的曲目可查看封面、标签、LRC 和预期 Signal Path；主动播放后才同步时间轴。底部播放器始终反映实际播放。普通播放页无 ID 时跟随当前播放曲目。
- 密码最短 8 字符，首次改密与日常改密均生效，既有密码哈希不变。
- 顶部搜索按钮宽度、等宽库统计、曲目按钮间距；目录路径栏紧凑化、默认树宽 224px（桌面拖拽或键盘左右键调整，记住偏好）、当前目录及条目右键/省略号菜单；桌面播放详情采用自适应双栏，手机保持纵向。

回归：`python -m unittest discover -s tests -v`；`cd frontend && node --test tests/playback-context.test.js`。

## v0.1.8 音质与缓存

- 在 Signal Path 或设置中选择 Original、FLAC 最高 24/96、24/48、16/44.1、AAC-LC 320/256/128 kbps。宽屏底部播放器也提供快捷选择。默认 Original；可为每个浏览器选择独立音质或跟随服务器默认。
- macOS: 先运行 `ffmpeg -version`、`ffprobe -version`。若没有安装，使用兼容 macOS 13.5 的现有 FFmpeg 二进制或 `brew install ffmpeg`（Homebrew 对旧 macOS 的支持和预编译包情况需自行确认）。Ubuntu/Debian: `sudo apt update && sudo apt install ffmpeg`。两项命令须在启动 Flask 的同一环境 PATH 中可见。
- 转码由单工作线程完整生成 M4A/FLAC，再通过带认证的 HTTP Range 传输。正在执行的预转码不会被中途强杀，等待中的当前曲目优先。下一首预转码使用实际播放队列和随机计划；不预转码整张专辑。
- 独立缓存目录为 `DATA_DIR/cache/audio`（默认 `data/cache/audio`），不属于音乐库。默认 512 MiB、最后访问 24 小时、LRU+TTL；允许手动清除未使用缓存。播放/准备时的短期租约（180 秒；客户端每 45 秒续租）保护文件，后台暂停计时器可能失效，资源失效后点击播放可重新准备。容量是回收目标，不是硬磁盘配额：生成中、受保护文件可能临时超出。仅完成文件纳入容量显示；FFmpeg 任务最多 900 秒。保持单进程部署。
- 已兼容的低规格 FLAC/AAC 不重复编码；有损音源选择 FLAC 档位保留原编码，不制造伪无损。AAC 的 kbps 是编码目标，实际值及文件大小来自 FFprobe/磁盘。多声道 AAC 转码限制为最多双声道。FLAC 降位深使用三角 dithering。
- 首次冷缓存需等待完整转码；失败不自动回退 Original。Safari 在异步准备后可能需要再按一次播放。Signal Path 展示媒体就绪与播放状态、ReadyState、获授权的设备名称，以及默认 AudioContext 探测的设备首选采样率、最大声道数与有效延迟。输出设备探测仅在播放器暂停且未准备或缓冲音频时执行，结果在浏览器会话内共享；播放中查看 Signal Path、窗口重新获得焦点或手动刷新沿用已有结果，暂停后完成待执行的探测。设备变化使缓存失效，尚未探测时显示未知。探测不接入播放链路。首选采样率与 STREAM 不一致时提示可能重采样。HTMLAudioElement 内部 PCM 规格及 DAC 实际输出/bit-perfect 仍不可直接读取。
- 不需要数据库迁移或重扫。原始文件、标签、封面/歌词规则、歌单、认证均不写入或改变。配置缺省字段自动兼容。
- 验证命令：`python3 -m unittest discover -s tests -p 'test_*.py'`；`node --test tests/*.mjs`。

## 在线歌词（v0.1.9）

封面页提供独立的随机与循环按钮，收藏和添加至歌单使用快捷入口。设置 → 外观 → 封面模糊背景可为封面及歌词页启用放大模糊的封面背景（默认关闭，保存在当前浏览器）。同步歌词页桌面端保留在线搜索与跟随按钮，三点菜单调整译文、时间偏移，并提供收藏与添加至歌单；移动端所有歌词操作集中在右下角半透明磨砂三点菜单，曲目信息固定在歌词上方，仅歌词列表滚动。播放详情的四个切换图标与曲名共用页头；音乐库、歌单、下载与播放队列的数量显示在对应标题旁，下载容量紧邻已下载曲目数量。顶部导航随当前页面更新。曲目信息页的收藏、添加至歌单和 FLAC 管理集中在三点菜单。进入同步歌词 → 在线搜索。默认用当前曲目本地 ARTIST - TITLE 搜索，可修改关键词；选中网易云结果后预览完整双行 LRC，选择仅本次使用或保存并使用。保存目录沿用设置 → 同步歌词 → 独立歌词目录（应为已存在、可写的绝对路径）；已有同名文件需确认覆盖。无需修改 FLAC 或重新扫描。若同目录优先且已有 sidecar，保存的独立歌词会立即显示，下一次加载仍以设置的优先级为准。检测本地歌词更新是手动操作，仅比较当前匹配 LRC 中 song_id/version 与远端原文版本；不会自动下载覆盖。临时歌词正文不持久化，曲目时间偏移会独立保存；更新歌词不清除校准。浏览器缓存曲目时会同时保存当时的歌词校准，离线模式调整仍为临时值。

## FLAC Manager（v0.1.14）

在曲目菜单、文件目录菜单、专辑详情或曲目信息中选择「管理 FLAC」。独立 Block 中心工作区：选择原始 Metadata Block 即可在下方查看或编辑。Vorbis Comment 管理 Vendor 和有序标签，Picture 管理对应图片，Padding 管理长度，STREAMINFO 只读；计算信息和 mora 结构验证各自独立。所有来源都允许手动编辑。

- 检查、编辑草稿、取消、预览均不写音乐文件。Review & Save 打开差异预览，只有弹窗内 Save 才提交。后端以源文件快照和签名绑定预览。
- 仅支持已索引、可访问且原生 fLaC 头的 FLAC。每次选取最多 100 个文件；批量 Block 编辑需要 Block Code 序列一致，批量标签还需字段大小写和顺序一致。支持删除、重排非 STREAMINFO Block，新增 Picture、Padding、缺失的 Vorbis Comment；可在一次保存中编辑多个 Picture。目录封面不再属于管理工作区。
- 显式保存时创建同目录临时副本，使用 Mutagen FLAC.save(padding=...) 写入，再验证 STREAMINFO、未修改的非 Padding Block payload 和压缩音频数据，校验后逐文件原子替换。单个末尾 Padding 默认保留长度；多个/非末尾 Padding 会归并至末尾，缺失或删除全部 Padding 会新增零长度块，预览明确显示变化。若 Mutagen 不能保留未修改的非 Padding Block，则拒绝保存。全部临时文件预先验证，批量替换不是跨文件事务；若中途失败，报告已经保存及未保存的文件。暂不保留完整自动备份。硬链接文件不支持此版本的替换。
- 保存后定向刷新索引，Track ID、收藏、歌单不改变。专辑字段修改可能导致专辑重新分组。文件系统 ACL、所有者、macOS 特殊扩展属性等未承诺逐项保留。
- Computed Information 中可计算校验和，Structure Validation 以状态标签显示检查结果，仅失败项列出实际值和期望值。File MD5 和音频帧 SHA-256 按需计算，PCM 完整性使用 flac CLI（可选）或 FFmpeg（8/16/24/32 bit）。没有新 Python/npm 依赖。

## 客户端离线音乐

Downloads 在浏览器 IndexedDB 内保存用户选择音质的完整音频、封面、歌词及曲目快照。在曲目、专辑、歌单或目录的操作入口点击“缓存到浏览器”，原地弹窗选择下载音质并开始下载；提交后关闭弹窗，通知提供下载页入口，任务在应用内切换页面时继续。Downloads 仅管理已下载曲目和下载任务；已下载列表支持搜索、分页、本页多选及批量删除，单曲和批量操作通过各自的三点菜单进入，在线与离线模式通过顶栏图标切换。已下载或排队中的曲目显示对应状态，批量下载跳过重复项。下载与在线音质独立；单首下载完成后才提交记录，删除只影响本设备。已下载音频由同一 Player Store 和播放/歌词界面读取，在线与离线的队列和位置分别保存。Offline 模式只开放下载和本地播放相关页面，不连接服务端；切回 Online 时重新连接和验证会话。退出在线登录撤销本设备的离线访问资格，下载文件仍保留供重新认证后使用。

客户端的公共播放器负责 Audio 生命周期、队列、播放控制和会话持久化。网络资源策略负责音质转换、预取、续租和播放统计；离线资源策略负责本地文件读取和释放，完整临时缓存作为网络策略的扩展。两者共用播放组件、歌词同步和曲目信息界面。离线功能通过独立启动入口接入应用，工作区提供资源读取、导航和可选下载界面；默认工作区可独立运行在线模式。服务端通过独立公开应用壳模块提供离线文档缓存。

普通 HTTP 生产构建生成自包含的离线应用入口，根路径使用浏览器原生长期 HTTP 缓存。公开应用入口不刷新 Session Cookie，也不按 Cookie 区分缓存；登录认证和会话续期由原有 API 处理。从生产服务根地址启动的应用使用 hash 路由进行在线导航，Offline 使用内存路由；两种模式在当前文档内切换。设置 → 播放缓存可联网更新并重载应用入口。首次安装或更新主屏幕应用前，联网打开生产服务根地址，登录、下载并进入 Offline；从该根地址添加主屏幕图标。普通深链接仍可在线打开，设置中更新离线入口可回到根地址。浏览器可能回收页面缓存或 IndexedDB；重新联网刷新入口或重新下载即可恢复。Vite 开发模式可管理本地下载，但冷启动需使用生产构建及 Flask 静态入口。

设置中的播放缓存默认 Range 206；选择完整音频缓存后，当前播放资源额外下载到 IndexedDB，完成后可在播放故障时从本地副本继续。切歌取消旧缓存任务。主动下载独立于临时缓存，按实际字节数统计用量；浏览器存储不足时会提示错误。
