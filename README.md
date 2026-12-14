# Resonance

**Personal Music Library** — 面向个人音乐收藏的自托管 Web 播放器、音乐库与元数据管理工具。

将本地硬盘、外置磁盘或 NAS 上的音乐目录交给 Resonance，即可在电脑与手机浏览器中浏览收藏、播放原始音频、整理歌单、查看同步歌词和管理音乐资料。内置扩展提供在线元数据、音频检查、FLAC 编辑及文件整理等能力。

[快速开始](#快速开始) · [功能](#功能) · [音乐库](#音乐库与文件管理) · [元数据](#元数据) · [扩展](#扩展) · [开发与接口](#开发与接口)

## 功能

- **音乐库**：专辑、艺术家、作曲家、曲目、流派、音源和实际文件目录，支持全局搜索、局部扫描、收藏及多版本查找。
- **播放**：原始音频、可选转码档位、播放队列、随机与循环、同步双语歌词、Track Credits 和 Signal Path。
- **收藏**：独立曲目收藏、专辑收藏、自定义歌单、JSON / M3U8 导入导出、最近活动和聆听统计。
- **离线音乐**：将所选音质的完整音频、封面和歌词下载到当前浏览器，在 Online 与 Offline 工作区之间切换。
- **元数据**：专辑及曲目外置字段、来源记录、平台商品关联、在线获取、批量补全。
- **文件管理**：新建目录、重命名、跨音乐库移动、Album Organizer、FLAC Block 与标签编辑。
- **扩展**：统一的插件管理与操作入口，按需启停各项工具。
- **界面**：适配桌面及手机的响应式布局，Dark / Light / System 主题。

## 快速开始

### 环境

| 组件 | 要求 |
|---|---|
| Python | 3.10+，支持 `venv` |
| Node.js | 20.19+ 或 22.12+，推荐 LTS |
| npm | 安装并构建前端依赖 |
| FFmpeg / FFprobe | 音频转码及部分音频校验功能 |
| FLAC CLI | 音频完整性检查 |

首次安装需要访问 PyPI 和 npm registry。原始音频播放由浏览器原生媒体引擎提供。

### 安装与启动

在解压后的项目根目录执行：

```bash
chmod +x setup.sh start.sh
./setup.sh
./start.sh
```

安装脚本创建 `.venv`、安装依赖、构建前端，在首次安装时生成 `.env`。生产服务由 Waitress 在 `127.0.0.1:8080` 提供，前端与 API 使用同一源。

macOS 本地开发使用 [README-MAC.md](README-MAC.md)。

### HTTPS 部署

使用 HTTPS 反向代理访问生产服务。例如 Caddy：

```caddyfile
music.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

配置域名及 DNS 后访问 `https://music.example.com`。反向代理应完整转发音频 Range / If-Range 请求及响应，并支持 `/api/events` 的 SSE 长连接和即时转发。

使用普通用户运行单个 Waitress 进程，以便曲库扫描、事件和扩展任务共享进程内状态。播放需要音乐目录的读取权限；文件整理、FLAC 写入和歌词保存需要相应目录及文件的写权限。

可信局域网内可以使用 HTTP 预览：

```bash
HOST=0.0.0.0 PORT=8080 COOKIE_SECURE=0 ./start.sh
```

手机访问 `http://服务器内网IP:8080`。HTTP 会明文传输密码、Cookie、Token 和媒体，请将这种模式限定在可信局域网，公网使用 HTTPS。

### 首次使用

1. 在首次启动日志中读取 `Username: admin` 与 `Initial password:`，登录并设置至少 8 个字符的新密码。
2. 进入「设置 → 音乐库」，添加服务器上的绝对路径，例如 `/mnt/music` 或 `/Volumes/T7/Music`。多个音乐库根目录应互不重叠；NAS 及外置磁盘由操作系统负责挂载。
3. 配置封面优先级和同步歌词目录，点击「保存并扫描」。
4. 扫描完成后，在专辑、曲目或文件目录中选择音乐开始播放。
5. 在「设置 → 插件管理」中启用需要的扩展。

忘记管理员密码时，停止服务并备份 `DATA_DIR`，将 `auth.sqlite3` 移至受保护位置，再启动服务生成新的初始密码。保留音乐库数据库与 `.env`；首次密码日志应妥善保管。

## 音乐库与文件管理

### 浏览、搜索和索引

首页提供收藏、主创艺术家、专辑、曲目统计，以及最近添加、最近播放和聆听排行。最近活动按专辑身份去重；最近添加按可用曲目的最近入库时间排列，最近播放按最后实际聆听时间排列。聆听排行支持按时间范围查看。

全局搜索（Cmd/Ctrl+K）在所有在线音乐库中查询艺术家、专辑与曲目。匹配使用 Unicode NFC、大小写折叠及关联 Metadata；艺术家别名参与搜索。搜索结果保留各发行和音源的独立身份。曲目、收藏、歌单等列表支持筛选和排序，并按页面保存浏览偏好。桌面应用顶栏按最近一次访问的页面去重返回及前进历史；手机「更多」记忆最近子页面及内容面板位置，Online 和 Offline 各自保存浏览偏好。

文件目录查询实际文件系统，包含未索引文件及空目录。搜索可选择全部音乐库、当前音乐库或当前目录；全库搜索按音乐库独立显示结果和错误状态。打开搜索结果中的目录后，可在真实父目录与原搜索现场之间返回。所有文件操作使用结果所属的音乐库和相对路径。

顶部扫描按钮执行全库增量扫描，设置和目录菜单提供指定音乐库、目录及子目录的局部扫描。完整重扫强制读取 Metadata。扫描在后台运行，通过事件通道同步进度及索引变化；浏览器可以在扫描期间继续浏览。

增量扫描根据文件及相关资料的变化更新索引，完整重扫重新读取标签。文件读取失败时保留记录并标记失效；目录遍历失败或目录身份变化时保留原有记录，避免根据不完整的目录结果误判文件缺失。重新挂载音乐库并扫描可恢复原路径记录。

### 文件路径与隐藏项

音乐库路径统一使用根目录 ID 和相对路径，所有音乐文件入口遵循同一隐藏项规则：**相对于音乐库根目录，任一路径段以 `.` 开头的文件或目录均排除**，包括 macOS AppleDouble `._*`、`.DS_Store` 和隐藏子目录。普通文件名中间的点（例如 `Album.v2`）正常使用。

扫描、目录浏览、搜索、校验、FLAC 管理、歌词匹配与文件整理采用统一的可见范围。移动或重命名仅处理可见项目；隐藏项留在原位置，包含遗留隐藏项的源目录保留，空出的目录清理。

文件访问验证根目录边界。递归扫描跳过符号链接，文件移动拒绝可见范围内的符号链接，避免处理音乐库之外的文件。

### 文件操作

目录菜单支持新建子目录、重命名和移动，音乐库根节点提供新建子目录。单文件操作处理选定文件；目录操作递归处理可见文件及子目录，保留空子目录。目标位置通过公共音乐库选择器指定，支持跨库移动。

操作使用曲库锁及共享位置迁移事务。已有索引的音频会定向更新 Track ID，并迁移入库时间、收藏、歌单位置、聆听记录、歌词偏移及曲目外置元数据；未索引文件移动后仍由扫描入库。完整专辑一对一迁移时保留专辑元数据和收藏，关联按专辑移动规则处理。

移动前校验目标路径、文件身份及索引冲突；跨文件系统复制后验证 SHA-256，再移除源文件。普通失败回滚当前操作。进程意外中止或恢复失败时，应按实际源、目标路径检查保留的文件。实际目标文件冲突始终阻止覆盖。已移动曲目若仍在旧播放队列中，请重新加入队列。

### 曲目、专辑和人物身份

| 身份 | 规则 |
|---|---|
| Track | 音乐库 ID + 相对文件路径 |
| Album | 音乐库 ID + Album Artist + Album + 音源 + 可用发行 ID |
| Artist | 稳定人物 ID，使用演唱与主创关系；已删除的 ID 不分配给其他人物 |
| Composer | 基于有效 Composer 的人物关系，复用同名 Artist Identity |

专辑日期用于显示和年份信息；同名、同主创、同音源且无不同发行 ID 的专辑可归为同一专辑。缺少专辑名称的曲目按单曲展示。音源优先从 mora、OTOTOY、Qobuz 的原始平台标签识别，其次读取最近上级目录第一个非空 `[...]` 标记，保留原文；未识别时为 Unknown。

艺术家列表默认显示 Album Artist 主创身份，「全部艺术家」同时纳入 Track Artist 参与身份。详情区分主创与参与专辑；主创专辑可按发行类别分组，浏览器记忆分组偏好。收藏、曲目及播放按 Track Artist 关系查询。作曲家独立按有效 Composer 浏览作品，人物置顶状态按艺术家与作曲家角色分别保存。流派按有效 Album Genre 和 Track Genre 建立独立关系。

艺术家设置支持自定义分隔符、受保护名称和别名归并。真实多值标签优先解析，受保护名称保留原有边界；别名按 NFC、大小写折叠匹配并归入最终身份。身份归并保留资料，可选择头像及构图，解除别名可恢复源身份。规则保存后通过已有原始标签更新关系索引。原始音乐署名与专辑身份依照原始 Metadata。

头像支持上传 JPEG、PNG、WebP、下载原图和删除。艺术家详情提供 Avatar / Banner 展示、裁剪焦点、模糊背景、全图预览及置顶。原图和展示设置随人物身份保存，列表及详情使用适当尺寸的展示图。

### 失效记录合并与清理

外部移动或改名会生成新路径身份，旧索引保留为失效记录。通过曲目菜单「合并记录」可将失效记录合并到确认存在的目标曲目；原文件仍可访问时受到保护。同一实际文件的 Unicode 或大小写路径别名可按索引与文件身份核对后归并。

| 数据 | 合并策略 |
|---|---|
| 曲目收藏、歌单、聆听记录 | 转入目标，重复歌单条目保留最早位置 |
| 入库时间、歌词偏移 | 保留较早入库时间，偏移冲突由用户选择 |
| `track_meta` | 字段及来源迁移，实际冲突由用户选择 |
| `album_meta` | 跨专辑合并最后一条旧曲目时，选择合并或移除旧专辑资料及收藏；旧专辑仍有曲目时保留资料 |
| 商品 `identifiers` | 目标专辑关联保持原样，舍弃被清理旧专辑的关联 |
| `metadata_cache` | 平台商品级共享缓存，独立保留 |

显式合并旧专辑资料时，实际字段及来源冲突由用户决定。旧专辑仍有曲目时，其原关联继续保留。原文件重新入库将成为独立曲目。

设置 → 音乐库索引 → 音乐库维护的曲目页支持搜索、按个人数据筛选、跨页多选及批量清理。一键清除处理已移除音乐库的失效记录或在线音乐库中确认缺失的文件；暂时离线和无法确认的文件需要用户单独处理。清理会永久删除相应个人数据及曲目外置元数据，最后一条曲目移除时还会清理专辑资料和收藏。执行前核对预览和确认范围。音乐文件与本设备下载独立于索引生命周期。一键清除同时预览并清理没有任何曲目记录的专辑资料及收藏；移除所选只处理选定曲目及其随附资料。

人物页按共享人物身份管理无曲目关联的资料，艺术家与作曲家的关联统一核对。仍有曲目或别名关联的身份受到保护；有自定义头像、置顶或展示设置的孤立人物需要手动选择并确认。缓存页可按类别回收无引用的人物图片、专辑封面及波形缓存。

## 播放、收藏与歌词

### 播放与音质

播放器提供进度、暂停、切歌、队列、随机、循环、音量和浏览器支持的 Media Session。底部播放器与 NOW PLAYING 侧栏共享实际播放计划；侧栏可切换歌词和队列，拖动分隔线调整空间。播放详情包含封面、同步歌词、曲目信息、Track Credits 和 Signal Path。

设置 → 外观 → 播放进度条可选择普通或波形样式，按当前浏览器保存。波形展示原始音源的时间振幅包络，支持点击、拖动及键盘定位；服务端按需分析音源并缓存，音源变化时重新分析。分析尚未完成、分析失败、缺少 FFmpeg / FFprobe 或处于 Offline 时使用普通进度条。手机底部迷你播放器使用简洁的进度指示线。

整组播放按当前全部筛选结果加载；专辑封面的播放按钮可直接播放整张专辑。清空队列会停止播放。大型曲库随机播放按需补充待播曲目，优先避开最近历史、当前与待播曲目，减少一次加载整个曲库的开销；手动添加按实际队列顺序处理。Browser 队列及播放进度按浏览器保存，Online 和 Offline 分别恢复。

Browser 默认音质为 Original，以认证 HTTP Range 请求传输原始音频。可用 FLAC 和 AAC 转码档位由服务端提供，在设置中选择；外部客户端可查询 `/api/quality-profiles`。转码需要 FFmpeg、FFprobe，服务端按需生成完整音频并预备下一首。低于目标规格的兼容音源使用直传，有损音源在 FLAC 档位保留原编码。首次转码需等待准备完成；Safari 异步准备后可能需要再次点击播放。

转码缓存按设置的容量与期限回收。当前播放和准备中的资源受到保护，因此容量是回收目标，活动资源可暂时超出上限。

Signal Path 展示原始音源、实际播放资源、处理过程、传输方式和设备首选采样率。DAC 实际输出规格由设备侧决定。

### Native Playback（macOS）

设置 → 播放 → 播放模式：Browser 在当前浏览器输出，Native 在运行 Resonance Server 的 Mac 上通过 mpv 输出。Native 需要支持 CoreAudio 的 mpv；设置中的 mpv 路径默认自动填入服务端 PATH 中的 mpv，可手动填写服务端可执行文件的绝对路径（支持 `~/`）。保存时自动检测 mpv 路径；也可手动刷新设备。留空可重新从 PATH 查找。路径和输出设备保存在 Native 设置中；可先保存有效路径，再选择输出设备。选择 Native 时必须明确选择输出设备，独占模式还必须取得硬件独占锁。未配置或不可用时拒绝播放，不自动选择系统默认设备。热拔和实际 macOS 集成仍需实机验收。

Native 队列和播放状态由服务端维护；各控制端共享同一个 Native 会话。切回 Browser 时可以保留或暂停 Native，关闭网页不会停止 Native。Browser 与 Native 不复制队列、音量或音质偏好，Offline 仍使用 Browser。Native 设置和队列分别保存在 DATA_DIR/playback/native-settings.json 与 native-session.json，重启恢复暂停，不自动发声。设备音量独立保存，首次使用默认为 mpv 软件音量 20%，更改 mpv 路径、设备或独占模式暂停当前播放。

Native 不转码、不使用 Browser 播放缓存或淡入淡出。PlayBar 音质区域显示实际设备采样率及独占/Bit-perfect 状态；Signal Path 区分源、解码、软件音量、mpv 输出与硬件格式。Bit-perfect 按实际已知的透明 PCM 路径条件判定，未知不点亮。软件音量 100% 是单位增益，不会因启用独占或 Bit-perfect 自动提高音量。首版不包含硬件音量控制、DSD、跨采样率无缝及其他平台 Native。

Native API 位于 `/api/playback/native`，通过现有认证与事件流提供设备能力、设置、状态及受限领域命令；管理员可以配置服务端可信的 mpv 可执行文件路径，设备探测和播放均以服务端进程身份执行该程序；播放命令只接受曲库曲目 ID，不接受任意音频文件路径或 mpv 原始命令。

### 聆听统计

服务端按实际在线聆听区间统计时长和播放次数，暂停、缓冲及跳过的进度不计时。会话达到最低聆听门槛后进入记录，播放次数依据曲目时长和累计有效播放时间判定。每个播放会话最多计一次，循环重播开启新会话。具体门槛及前后端共同规则见 [`contracts/listening.json`](contracts/listening.json)。

聆听区间按会话提交并去重，已达记录门槛的区间定期及在暂停、切歌时保存，未确认批次可重试。时间范围统计按实际区间交集分配时长，播放次数归属首次达标时间。合作曲目为每位 Track Artist 计入对应时长，全局按实际播放区间累计。突然关闭浏览器可能丢失尚未提交的最近区间。

设置 → 播放 → 淡入淡出可在播放、暂停及手动切歌时平滑调整音量，仅对当前浏览器生效。自然播完、进度定位及音质切换保持直接行为；不支持程序化音量控制的浏览器直接播放。播放详情加载音源失败时显示可重试提示。

### 收藏与歌单

曲目收藏和专辑收藏独立保存。曲目列表通过收藏按钮和更多菜单管理收藏及歌单。曲目列表和曲目信息可进入所属专辑及艺术家详情；曲目信息的基础元数据专辑值也可跳转，收藏按钮独立于更多菜单。歌单支持创建、重命名、删除、添加、移除、批量管理和手动排序。临时筛选与排序用于当前播放或浏览，恢复自定义顺序后可编辑歌单顺序。批量添加检测重复曲目，导入则跳过重复项。

歌单与曲目收藏支持以下交换格式：

| 格式 | 内容与匹配 |
|---|---|
| JSON | `format`（`resonance.playlist` / `resonance.favorites`）、`name`、`tracks`；曲目字段为 `library_id`、`relative_path`、`title`、`artist`、`album` |
| M3U8 | UTF-8、服务器绝对路径、`#EXTINF` |

JSON 可选择路径匹配（音乐库 ID + 相对路径）或 Metadata 匹配（Artist + Title + Album，三项均非空，NFC、大小写及首尾空白归一化）；M3U8 使用绝对路径匹配。预览列出匹配、多候选及未匹配曲目，多候选手动选择。确认后按文件顺序导入有效选择，跳过重复。单次导入限 16 MiB、10000 首曲目。

### 同步歌词

在设置中配置同目录同名 LRC、独立歌词目录及优先级。独立目录使用 `ARTIST - TITLE.lrc` 文件名，支持 Unicode NFC 及大小写容错，歧义需手动处理。单个 LRC 内相邻两行时间戳相同且非空时，将第二行作为译文。支持 UTF-8/UTF-16 BOM、不同小数位时间戳及 `[offset:...]`。

歌词提供跟随滚动、点击跳转、译文切换和按曲目保存的时间偏移；工具栏可直接切换跟随状态，在线时支持收藏。正值提前显示，负值延迟，零清除校准；校准与 LRC 自带 offset 分开处理。在线歌词工具见 [NetEase Cloud Music Lyrics](#netease-cloud-music-lyrics)。

## 离线音乐

从曲目、专辑、歌单或目录菜单选择「缓存到浏览器」，指定下载音质。下载页管理任务及完成的音乐，完整音频、封面、歌词和曲目快照保存于 IndexedDB。下载任务在页面间继续运行，已下载或已排队的曲目自动跳过。删除操作作用于当前设备的下载文件。

使用顶栏图标在 Online / Offline 工作区之间切换。Offline 使用本地下载、队列和播放资源；切回 Online 时验证服务端会话。退出登录会撤销当前设备的离线访问资格，重新认证后可使用保留的下载。

联网打开生产服务根地址，登录、下载音乐并进入 Offline，即可从根地址添加主屏幕应用。设置 → 播放缓存 → 更新离线入口可联网刷新应用。浏览器可能回收本地存储，必要时重新联网或下载。离线冷启动使用生产构建。

设置 → 播放缓存提供「按需加载」和「完整缓存」：前者随播放读取音频，后者同时下载整首当前曲目，在线播放故障时可从已完成的本地副本继续。切换后下次加载曲目时生效。临时播放缓存与主动下载的离线音乐分别管理。

## 元数据

### 数据层与编辑器

原始标签是音乐库的基础数据，外置元数据为用户提供独立的字段覆盖及来源记录。扫描与普通元数据编辑操作使用索引及数据库；显式 FLAC Manager Save 才写入原始音频。在线歌词的保存目标是配置的独立歌词目录。

在专辑详情的更多菜单选择「编辑专辑元数据」。编辑器使用专辑、曲目两个页签，共享草稿和保存操作；启用 Online Metadata Manager 后，页签同行提供平台商品关联及获取本页，字段旁可单独获取。清空本页作用于当前页签的外置字段草稿，恢复标签按钮移除指定曲目字段覆盖。

| 专辑字段 | 曲目字段 |
|---|---|
| Description | Release Date |
| Release Date | ISRC |
| Copyright | Copyright |
| Record Label | Composer |
| Genre | Lyricist |
| Release Type | Arranger |
| | Producer |
| | Genre |

日期字段使用完整 `YYYY-MM-DD`，曲目发行日期独立于专辑日期。Release Type 使用 Album、EP、Single、Compilation；Genre 与创作者支持多值。

外置元数据保存字段、来源及专辑商品关联。来源包括原始标签、自定义和在线来源，未注册的来源显示已保存的 ID。字段及来源定义见 [`contracts/metadata.json`](contracts/metadata.json)。

有效曲目 Metadata 优先使用保存的外置值（包括显式空值），再读取相应原始标签。移除覆盖恢复原始标签；Composer 与 ISRC 可主动采纳标签推荐值，保存时统一采纳本次编辑中已查看的非空推荐值，切换字段或页签保留待采纳状态。显式编辑、移除和清空优先。其他支持的曲目标签可明确采纳；仅查看不自动保存。缺少原始标签时不生成清空覆盖。曲目 Genre 独立于专辑 Genre；专辑缺少外置 Genre 时汇总可用曲目的原始 GENRE。

创作者保留结构化多值，普通字符串按艺术家分隔规则及受保护名称解析，规范化后去重并保留原拼写；手动输入保留用户确认的名称边界。ISRC 校验 12 字符标准录音编码，优先采用 mora 原始 ISRC 标签，其次采用标准 ISRC 标签。

专辑详情展示有效 Genre、音源、音质、介绍、日期、Release Type、曲目总数、时长及版权。Track Credits 展示 Primary Artist、有效创作者、Record Label 和 Copyright；版权展示按曲目外置、专辑外置及原始 COPYRIGHT 回退。有效 Composer 与 Genre 用于作曲家及流派关系索引。

### Online Metadata Manager

#### 获取与关联

平台商品关联集中管理当前专辑的外部商品。输入关键词或使用专辑名、专辑艺人快捷搜索，可并行查询启用的核心来源。各平台保留独立搜索结果和预览，可通过链接、ID 或缓存读取商品，也可刷新在线响应。原始元数据可展开、复制或下载。仅可解除的已保存来源关联显示可读取的缓存商品信息及当前采用该来源的专辑字段，无需联网。

明确点击「保存关联」或「解除关联」会立即提交关联操作。已有字段及来源随用户编辑独立保存。普通字段获取只填充当前草稿；点击编辑器保存时，字段与随草稿更新的关联原子提交。同一草稿可采用不同商品的字段，关联以最近确认的商品为准。显式更换或解除关联清除对应待提交关联，保留草稿字段。保存时核对实际修改平台的关联快照。

获取本页按字段的来源获取规范处理当前页签。已有可用关联时直接获取，缺少关联的平台跳过并汇总结果；所有相关平台均无关联时打开关联窗口，确认所需平台后继续获取。单字段获取可选择任一支持字段的来源。

#### 来源获取规范

Online Metadata Manager 设置提供来源获取规范、Providers 和 Qobuz 连接设置。每个字段配置按优先级排列的来源，可增删、调整顺序或恢复默认。空数组表示仅手动获取。单项获取优先选择首选来源，整页获取和批量补全按设定顺序查找。

标签（Tag）可手动选择，也可加入支持原始标签的字段来源顺序。Tag 使用索引中的原始标签，缺少标签时尝试后备来源并保留已保存值。Composer、ISRC 以外置字段是否已保存判断补全范围，其余已有有效标签的字段视为已提供。

自动获取按当前保存的顺序使用支持字段的来源；在线核心来源要求可用商品关联，缓存批量补全还要求有效在线缓存。已取得有效值后保存其实际来源。网络错误、平台不支持、字段缺失和未匹配分别反馈；缺失候选可继续尝试后备来源。

已匹配曲目的 Composer、Lyricist、Arranger、Producer、Genre、ISRC 确实缺少字段时，采用结果可保存显式空覆盖。Track Copyright、Track Release Date 及专辑字段采用有效非空候选；未匹配、请求失败或未选择的有效值保留草稿。采用商品及关联时检查原始标签 ISRC 与平台 ISRC，两侧均有效且不一致时需要确认。

#### 来源能力与字段语义

Apple Catalog 使用 JP storefront，日文及英文资料分别读取和缓存，Genre 使用英文。发行类别依据 Apple 的商品标题和合辑标记，合辑优先于 Single、EP；版权保留原文。Genre 默认采用首个非 Music 类别，可手动调整。曲目资料按实际返回的 Song 身份对应，部分商品响应保留声明的曲目总数。

Qobuz 使用账号所属市场的目录，支持专辑及曲目搜索、艺人发行列表和相关发行版本，商品详情以所选商品的完整响应为依据。

OTOTOY 作为专辑介绍的补充来源，在 Description 单字段获取窗口手动使用。商品原始资料可预览及缓存。各来源可提供的字段由 Provider 配置定义，实际可选来源以来源获取规范为准。

#### 曲目匹配与商品标记

商品详情统一呈现平台商品身份、原始曲目列表、碟轨位置、ISRC 和音频规格。字段获取与曲目匹配按 Provider 声明的映射解释同一原始商品证据。商品声明的曲目总数与实际返回的曲目数量分别保留，以处理不完整响应。在线日期按来源原始日历日期规范为 YYYY-MM-DD。

曲目元数据匹配使用一对一关系。唯一可信平台曲目 ID 或唯一一致 ISRC 可识别曲序变化；弱匹配依据唯一碟号、曲号及有效时长容差，缺少时长时使用同位置曲名及无 ISRC 冲突的证据。连续跨碟曲号可换算为碟内曲号。原生 mora 身份使用 UUID 与曲目级 materialNo。部分商品可使用唯一曲名与有效时长辅助识别曲序；歧义候选保持未匹配。

商品搜索与预览的 **Best Guess / Exact Match** 标记评估商品身份，和字段提取使用的曲目匹配是两个层级。商品匹配共用原生身份一对一配对、原生身份优先的判定及候选消歧；平台提供各自可用的商品证据、音频规格和原生身份。Apple / Qobuz 搜索在曲目响应不完整时读取对应缓存，已知冲突阻止弱证据匹配。

- mora Best Guess 要求唯一符合专辑名称、专辑艺人、曲目数量与音频规格的商品；Exact Match 验证同平台曲目 materialNo、原始来源及规格等身份依据。
- Apple / Qobuz 的完整商品 Best Guess 要求专辑名、艺人、曲目数量与位置结构一致，至少一首原始 ISRC 一致，可比较的 ISRC 和时长均无冲突；缺少一致 ISRC 的曲目使用标题与时长验证。Qobuz 另核对逐曲位深及采样率。完整商品证据用于严格验证，摘要仅在相应条件满足时用于判断。
- Exact Match 采用同平台原始商品及曲目身份的一对一证据，检查时长、规格、ISRC 冲突，可识别部分购买的发行。
- Apple / Qobuz 的全部本地曲目具有同一有效 UPC 时，可用其消除多个 Best Guess 候选的歧义；mora 摘要匹配要求唯一候选。同等 Exact Match 候选保持未标记。商品预览可依据完整结果修正搜索标记，采用商品仍由用户确认。

#### 批量补全

批量元数据补全位于 EXTENSIONS。搜索与来源筛选在桌面及手机使用统一字号；窄屏页签保持单行，超出可视范围时可横向滑动，不显示滚动条。按当前资料状态筛选专辑：

- 可补全：存在可执行的缺失字段写入计划。
- 未处理：仍有缺失字段，且没有可用商品缓存或非空已保存的目标字段。有缺失字段时，单独的商品关联、原始标签或空覆盖不足以构成已处理证据。
- 已处理：当前没有可补写字段，且已有可用缓存、已保存目标字段或字段齐全。
- 全部专辑：浏览所有专辑，可结合搜索及跨页选择。未处理与 Tag 可补全可能重叠；缓存读取或 ISRC 比较失败单独反馈。

检查视图支持 Partial、ISRC 不一致及原商品差异，可结合搜索查看全部专辑。Partial 比较本地可用曲目数量与来源商品的缓存总数；ISRC 不一致可比较原始标签与已保存值、平台之间或全部证据。

原商品差异针对已关联的同源 mora / Qobuz 缓存，分别展示商品身份差异、音频规格差异和曲目未匹配。同一曲目的身份及规格差异集中在规格明细。检查依据原生曲目身份优先建立一对一配对；mora 使用原始 UUID 对应的 materialNo，发行编号 distPartNo 属于发行信息。本地唯一 materialNo 未在商品中找到时，仅在商品曲目身份完整唯一、已有声明数量与实际一致且归一化曲名和已知时长能双向唯一对应时辅助配对。已匹配的曲目保持唯一归属，部分购买按实际本地曲目检查，歧义列为未匹配。辅助配对只服务诊断，商品搜索和字段补全继续按各自匹配规则执行。

音频规格按曲目和实际交付格式比较：AAC 不比较位深；Qobuz 逐曲最大规格用于识别上限冲突；mora 曲目规格缺失或为零时采用兼容交付格式的商品规格。仅在证据足以确定时报告差异。检查读取已有缓存，保持曲库及商品关联原样。

Provider 配置、缓存解析及 ISRC 比较失败分别展示错误原因；受影响的来源暂不用于补全，其他可用来源继续处理。原商品检查失败独立反馈，写入计划及其签名按补全证据生成。不可用的关联保留，便于修复来源配置。检查失败数量针对全部专辑，可通过「查看全部专辑」定位问题并保留已有选择。

补全使用已关联的原始缓存、原始标签及来源规范，预览展示计划写入字段、值、来源与缺失原因。保留已有外置值，包括显式空值；Composer 和 ISRC 以外置字段是否已保存判断补全范围。写入前核对预览和实际相关状态，并对选定字段涉及的 ISRC 冲突确认。每张专辑独立事务提交，停止任务保留已完成结果。

#### 商品缓存与持久化

共享 Catalog / Provider 负责平台查询、解析、匹配及原始响应缓存。缓存以平台商品身份、连接范围和语言隔离，保留原始响应及校验信息，供元数据管理、目录整理和下载工具复用。本地音源识别依赖原始标签，独立于在线来源，因此本地扫描与文件整理可在没有在线连接时使用。

专辑关联保存用户确认的各平台商品身份。解除关联保留已保存字段及来源；完整专辑迁移保留关联，遇到同平台不同商品时目标关联优先，其他关联随专辑迁移。失效曲目合并采用前述归并规则。平台商品缓存独立于本地曲目和专辑身份。

批量元数据补全的「未关联缓存」按商品汇总可清理的原始响应，显示缓存份数、总大小及最近获取时间，支持来源筛选、搜索和批量选择。保留仍被专辑资料引用、与本地原商品对应或正在使用的缓存；无已知关联但来源缺失或缓存内容无法读取的商品仍可选择清理，确认时明确提示；已有专辑关联或下载任务无法核验时保留对应来源的缓存。清理只移除所选商品的缓存，已保存元数据及来源保持原样，再次获取时可能需要联网。

### 自定义 Provider

Provider 配置位于 `DATA_DIR/extensions/catalog/providers/*.json`，内置预设见 [`backend/extensions/catalog/presets/`](backend/extensions/catalog/presets/)。修改配置后在 Providers 页签重新加载，`enabled: false` 停用对应来源。配置错误、重复 ID 或来源能力加载失败时显示对应错误；其他有效来源继续提供服务。修复配置后重新加载。

`role: core`（默认）参与商品关联、来源获取规范和批量补全；`role: supplemental` 用于支持字段的手动获取。两种角色共用商品身份、字段映射与缓存。

声明式 API 支持以下结构：

```json
{
  "id": "mycatalog",
  "label": "My Catalog",
  "api": {
    "baseUrl": "https://example.com/api",
    "search": {
      "path": "/search",
      "params": {"q": "$keyword"},
      "items": "results",
      "fields": {"catalog": "id", "title": "title", "artist": "artist", "tracks": "count", "bits": "bits", "rate": "rate"}
    },
    "metadata": {
      "path": "/albums/$id",
      "fields": {"catalog": "id", "title": "title", "artist": "artist"}
    }
  },
  "response": {
    "albumRoot": "$.album",
    "tracksRoot": "$.tracks",
    "trackAttributes": "$"
  },
  "mapping": {
    "album": {"description": "about"},
    "track": {"composer": "credits.composer", "isrc": "isrc"}
  },
  "matching": {
    "remoteTrack": {"id": "id", "title": "title", "disc": "disc", "track": "number", "duration": "duration", "isrc": "isrc", "bits": "bits", "rate": "rate"}
  }
}
```

以上为示例接口，实际地址与字段按服务填写。`response` 指定响应根路径及曲目对象路径，映射使用相应对象的键、`.`、`[n]` 和 `$`。`null` 或未声明的标准字段表示不支持，未知字段视为无效配置。HTTP API 默认 GET，可指定 POST JSON、参数、Headers、超时及响应上限；本地 HTTP 服务需显式 `allowHttp: true`。特殊认证、分页和计算字段使用注册的 Python Handler。Provider ID 同时是持久化的来源及商品身份，变更前应确认已有绑定。

声明式来源共用商品匹配、曲目对应及录音证据比较。`matching.localProductTag` 与 `localTrackTag` 可声明本地原生商品和曲目标签，名称使用归一化的小写键。音质匹配使用 `remoteTrack.bits`、`rate`（Hz）和可选的 `channels`，搜索摘要可映射最大值和曲数。完整商品缓存优先用于匹配；ISRC 映射同时提供录音证据与字段获取。连接设置由来源 Handler 及所属设置组件提供。

来源顺序保存于 `DATA_DIR/extensions/metadata-manager/source-policy.json` 的 `album`、`track` 对象。实际字段映射与来源顺序分别管理，缓存可按更新后的映射重新提取。

## 扩展

在设置的「插件管理」中启用、停用或重试插件。菜单及独立页面由启用的插件提供，停用时停止新的调用并按生命周期完成在途操作。

| 插件（默认名称） | 固定 ID | 用途 |
|---|---|---|
| Demo | `demo` | 示例曲目信息对话框、页面及目录库 |
| Audio Integrity Checker | `audio_integrity` | FLAC 音频帧和 PCM MD5 检查 |
| mora Tag Validator | `mora_tag_validator` | mora 标签、Padding 及 Block 结构验证 |
| Apple Music Artist Artwork | `apple_artist_artwork` | 搜索、预览及保存艺术家图片 |
| Qobuz Downloader | `qobuz_downloader` | 下载、标签写入及专辑归档 |
| Album Organizer | `album_organizer` | 专辑目录整理与迁移 |
| Online Metadata Manager | `online_metadata_manager` | 在线商品关联、元数据获取、补全 |
| NetEase Cloud Music Lyrics | `netease_lyrics` | 在线歌词搜索、预览及保存 |
| FLAC Manager | `flac_manager` | FLAC Metadata Block 查看、编辑及验证 |

### 音频检查

从专辑或目录菜单选择「音频完整性检查」或「mora 标签检查」，检查该范围及子目录中可用曲目。报告提供进度、结果筛选、搜索及诊断详情；关闭或取消检查时终止当前任务。

- **音频完整性检查**：使用 FLAC CLI 检查音频帧及 STREAMINFO PCM MD5。缺少 CLI 时检查文件头，音频数据校验显示待确认。
- **mora 标签检查**：通过原始 mora 标记识别适用曲目，核对有序标签模板、Padding 和 Metadata Block 结构。报告展示实际值、期望值与差异；FLAC Manager 的 Structure Validation 提供同一规则的文件检查。

### Apple Music Artist Artwork

通过艺术家头像菜单进入，搜索艺术家或输入 Apple Music 艺术家／专辑链接、指定尺寸的 Apple CDN URL。预览并选择图片后下载原始 PNG；未知原图尺寸的公开页面仅提供预览。可选择查询地区，支持可选 `AM_DEVELOPER_TOKEN` 或 Apple Music Web Token。

### Qobuz Downloader

在「设置 → 插件管理」打开 Qobuz Downloader 连接设置，填写 App ID、App Secret 和 App Token；可通过获取按钮读取 Web Player 的 ID 和 Secret 候选。目录查询使用 App ID 与 Token，音频下载需要配套 Secret 及有效完整音频授权。

Qobuz 网络访问需要可选依赖：

```bash
.venv/bin/python -m pip install 'requests[socks]>=2.31,<3'
```

Downloader 与其他 Qobuz Catalog 使用者共享连接配置。Secret 和 Token 为服务端私有凭据，应妥善保护数据目录。代理支持 HTTP、HTTPS、SOCKS5、SOCKS5H（如 `socks5h://127.0.0.1:7891`），留空继承进程代理环境。测试连接检查目录响应；正在执行的任务使用启动时的连接配置。

输入专辑 URL 或 ID → 预览并选择曲目和音质 → 下载 → 确认标签、目标音乐库、目录及文件名 → 写入标签并保存。任务后台串行执行，支持暂停、继续、排队及历史记录。服务重启后未完成下载保持暂停。

默认目录形如 `Artist - Title (Year) [Qobuz] [FLAC 16-44]/01-Title.flac`，使用实际音频规格，多碟保留 CD 子目录。按 Qobuz 归档规则写入有序标签和 FLAC 元数据。目标目录冲突时停止发布，发布成功后可进入目录或扫描索引。

任务工作区位于音乐库之外，保存任务状态、原始响应、日志及原始音频。成功发布后按清理设置处理原始下载；写入失败保留原件，发布中断后核对目标目录再重试。

### Album Organizer

文件目录菜单中的「整理目录」递归读取实际 FLAC Vorbis Comment 与 STREAMINFO。以专辑目录、Album Artist 和 Album 分组，保留 CD 子目录及文件名。默认目录命名：

```text
AlbumArtist - Album (Year) [Source] [FLAC Bits-Rate]
```

44.1 kHz 简写为 44；混合规格使用 `16-44+24-48` 等组合。来源和年份由标签规则提取，来源不一致或未识别时手动确认。来源规则支持精确匹配、前缀、包含及 URL Host，按配置顺序采用首个匹配项。可在设置中调整规则；OTOTOY 使用 YEAR，Qobuz 与 Amazon Music 优先 ALBUMRELEASEDATE 后 DATE。

年份也可通过共享 Catalog 查询 mora、Apple JP 与 Qobuz，复用已确认商品及缓存。确认采用日期后生成源文件及目标路径预览；修改来源、年份或目录名需重新预览。

执行按专辑进行，共享音乐库文件迁移规则。归属明确的同名 LRC 随曲目移动，外置封面复制到目标，其他附属文件保留原处。同一实际位置的文件标记为无需移动。任务保存确认的计划和执行结果；普通失败回滚当前专辑，已完成专辑保留。进程中断时依据记录核对实际文件。

### NetEase Cloud Music Lyrics

在同步歌词页进入在线搜索，默认关键词为原始 `ARTIST - TITLE`。预览网易云结果的完整双行 LRC，选择「仅本次使用」或「保存并使用」。保存使用配置中已存在、可写的独立歌词目录；同名文件需要确认覆盖。手动检查更新使用当前 LRC 中的 `song_id` / `version` 和远端版本。

临时歌词由共享歌词会话显示；保存的 LRC 遵循本地歌词优先级。时间偏移独立保存。停用插件后恢复本地歌词来源。

### FLAC Manager

在曲目、专辑、目录或曲目信息菜单选择「编辑 FLAC 元数据」，查看及编辑原生 FLAC Metadata Block。支持有序 Vorbis Comment、Vendor、Picture、Padding、Block 增删与排序，STREAMINFO 只读。含多个 Vorbis Comment Block 的文件可在检查报告中诊断，编辑前需修复结构。Computed Information 提供按需校验，mora 插件提供 Structure Validation。

选择已索引、可访问的原生 FLAC 文件进行编辑。批量 Block 编辑要求 Block Code 序列一致，批量标签编辑要求字段大小写及顺序一致。编辑草稿后通过 Review & Save 检查差异并确认写入。

保存使用同目录临时副本，验证 STREAMINFO、未修改的非 Padding Block 及压缩音频帧后逐文件原子替换。Padding 保存为末尾单块，删除全部 Padding 时长度为 0 bytes。硬链接文件拒绝替换。批量保存中途失败会报告已保存与未保存文件；建议写入前备份，特别是依赖 ACL、所有者及特殊扩展属性的收藏。

成功保存后定向刷新索引，保留 Track ID 及个人数据；标签变化可导致专辑重新分组。File MD5、音频帧 SHA-256 与 PCM 完整性按需计算，PCM 校验使用 FLAC CLI 或支持相应位深的 FFmpeg。

## 数据与备份

默认数据位置相对于项目根目录：

| 路径 | 内容 |
|---|---|
| `.env` | `ADMIN_TOKEN`、`SESSION_SECRET` 等环境变量 |
| `data/auth.sqlite3` | 管理员凭据 |
| `data/config.json` | 音乐库、歌词、封面、音质及人物规则配置 |
| `data/library.sqlite3` | 曲库索引、人物、收藏、歌单、聆听、外置元数据与共享商品缓存 |
| `data/artwork/` | 封面缓存 |
| `data/artist-artwork/` | 自定义艺术家原图 |
| `data/cache/audio/` | 服务端转码缓存 |
| `data/extensions.json` | 插件启停配置 |
| `data/extensions/` | 扩展配置、Provider、任务和原始证据 |
| 浏览器 IndexedDB / 本地存储 | 下载音乐、播放缓存、队列、主题及页面偏好 |

可使用 `DATA_DIR`、`CONFIG_FILE`、`HOST`、`PORT`、`COOKIE_SECURE` 覆盖默认位置和服务设置。配置示例见 [config.example.json](config.example.json)。数据目录应放在音乐库之外。

音乐库及曲目入库时间使用 UTC 时间，普通扫描、标签编辑和确认的文件迁移保留入库时间；失效记录合并保留较早时间。

**备份**：停止服务后备份 `.env` 和完整 `DATA_DIR`（包括 SQLite 相关文件）。曲库可从音频重建索引，个人收藏、元数据、凭据及任务资料依赖数据目录。浏览器离线音乐独立保存在对应设备。

**更新**：停止服务，备份，应用项目文件，运行 `./setup.sh` 更新依赖与生产构建，再执行 `./start.sh`。

## 开发与接口

### 技术栈

| 层 | 技术 |
|---|---|
| Web | Vue 3、Vue Router、Pinia、Lucide、Vite、CSS |
| 服务 | Python、Flask、Waitress |
| 数据 | SQLite、Mutagen、Pillow |
| 音频 | 浏览器原生媒体引擎、可选 FFmpeg / FLAC CLI |

### 架构与扩展契约

后端由应用组装层、HTTP 接口层、业务领域和持久化层构成。Controller 负责请求与响应，Service 管理领域规则及事务，Repository 负责数据访问，Schema 定义持久化契约。跨领域查询采用专用读模型，跨领域写入共享事务及曲库操作锁，使文件身份、索引和个人数据保持一致。认证独立保存凭据；媒体服务负责资源读取和音频准备。扩展专用业务及数据归属于对应扩展，共享 Catalog 提供商品查询、匹配及缓存。标准曲库通过扩展契约使用可选能力，核心音乐库可独立运行。

前端由应用层、通用基础能力、业务领域和扩展宿主组成。应用层持有路由、导航、会话、工作区与共享上下文；页面组织渲染和交互，领域状态管理查询、编辑会话及生命周期。通用 UI、格式化和 HTTP 能力独立于具体业务。播放领域由 Player Store 统一协调队列、播放意图、会话恢复及用户操作；Browser Playback Strategy 持有唯一的浏览器媒体元素，负责媒体执行、事件、资源生命周期、淡化及输出诊断。Online 和 Offline 通过各自音源策略共享同一浏览器执行层，音源策略负责资源选择、加载及缓存。浏览器执行层提供实际媒体位置、单调时钟和播放速率用于聆听采样，并向完整播放缓存提供缓冲状态和事件通知；音源无需直接持有媒体元素。聆听会话身份由 Player Store 协调，在线音源负责统计批次与上报。元数据编辑器提供通用字段及保存，在线获取、关联与来源策略归属扩展。

扩展按固定 ID 注册，显示名称与身份分开管理。启停状态和功能数据以固定 ID 持久化；更改显示名称后重启后端并重新构建前端即可生效。移除扩展时保留其他扩展依赖的共享能力，重新启动及构建后按现存声明注册。扩展初始化失败单独报告，其他可用服务继续运行。

公共挂载与操作定义见 [`contracts/extensions.json`](contracts/extensions.json)，Catalog 字段状态及操作定义见 [`backend/extensions/catalog/contract.json`](backend/extensions/catalog/contract.json)。声明契约要求固定 snake_case ID 与目录一致，包含显示名及展示顺序；后端和前端分别提供注册入口。源码部署包含公共契约及所安装扩展的声明。

### 认证与 API

Web 使用单管理员账号 `admin`，密码以带随机盐的 PBKDF2-SHA256 保存于独立数据库。Web Session Cookie 使用 HttpOnly、SameSite=Strict，生产 HTTPS 下启用 Secure。修改密码撤销旧会话。

外部客户端使用 `.env` 中的 `ADMIN_TOKEN`，通过 `Authorization: Bearer <token>` 访问业务 API。浏览器非 GET 请求使用 `X-Resonance-Request: 1` 进行同源 CSRF 防护。登录、改密、退出使用 Web 认证流程。

主要接口：

| 路径（`/api` 前缀） | 方法 / 用途 |
|---|---|
| `/session`、`/login`、`/logout`、`/password` | Session GET；登录、退出、改密 POST |
| `/settings` | GET / PUT，服务配置 |
| `/scan` | GET 状态 / POST 扫描（`force`、可选 `root`、`folder`） |
| `/events` | GET，SSE |
| `/home`、`/stats`、`/search` | 首页、统计和全局搜索 |
| `/albums`、`/tracks`、`/artists`、`/composers`、`/genres`、`/sources` | 曲库查询 |
| `/tracks/<id>`、`/artists/<id>` | 曲目及人物详情 |
| `/albums/<id>/meta`、`/albums/<id>/track-meta` | 专辑与曲目外置字段，PUT / GET |
| `/tracks/<id>/merge` | GET 预览 / POST 确认合并 |
| `/tracks/unavailable`、`/tracks/unavailable/remove/preview`、`/tracks/unavailable/remove` | 失效索引查询及清理 |
| `/folders/<root>`、`/folders/operate` | 目录 GET、文件操作 POST |
| `/stream/<id>`、`/download/<id>` | 认证媒体流及下载 |
| `/quality-profiles`、`/stream/prepare`、`/stream/status/<key>`、`/stream/cached/<key>` | 音质资源准备与访问 |
| `/artwork/<key>`、`/lyrics/<id>`、`/lyrics/<id>/offset` | 封面、歌词及偏移 |
| `/collection`、`/collection/export`、`/collection/import/preview`、`/collection/import` | 收藏及歌单交换 |
| `/playlists`、`/playlists/<id>` | 歌单 GET / POST、详情 GET / PATCH / DELETE |
| `/playlists/<id>/items`、`/items/<item_id>`、`/order` | 添加、移除、排序（对应歌单路径） |
| `/favorites/<id>`、`/albums/<id>/favorite`、`/play-events` | 收藏及聆听事件 |

目录操作使用 `POST /api/folders/operate`，`action` 为 `mkdir`、`rename`、`move`。`root` 与 `path` 指定源位置（空相对路径代表根目录）；重命名及移动提供 `directory`，新建及重命名提供 `name`，移动提供目标父目录 `target_root`、`target_path`。

扩展管理使用 `GET /api/extensions`（可用 ID）、`GET /api/extensions/manage` 及 `PUT /api/extensions/manage/<id>`（`{"enabled": true}`）。业务操作统一通过 `POST /api/extensions/dispatch`，请求为 `{extension, action, params}`，成功返回 `{ok: true, data}`，错误返回 HTTP 错误状态及 `{ok: false, error}`。请求头声明的目标扩展与操作须与正文一致，供注册检查及请求大小限制使用。错误响应保留可用的机器可读 `code`，例如资源不可访问的 `resource_unavailable`；用户反馈使用 `error`。

SSE 使用同源认证，`snapshot` 同步当前状态，`scan.state` 及 `library.changed` 通知进度和索引刷新。连接达到上限时客户端退避重连；页面断开后后台扫描继续，重新连接同步已提交状态。

### 测试

在项目根目录执行：

```bash
.venv/bin/python -m unittest discover -s tests/backend -p 'test_*.py'
```

```bash
node --test tests/frontend/*/*.test.mjs
```

```bash
cd frontend && npm run build
```

测试集中在 `tests/`，前后端按功能领域分组，公共测试夹具与用例分开。测试关注稳定的业务行为、数据完整性、接口契约及交互边界；普通文案和纯视觉样式通过界面验收。使用隔离临时音乐库测试扫描、文件事务及标签保存。安装 FFmpeg 和 FLAC CLI 可覆盖音频相关用例；浏览器与设备行为在实际部署环境验证。

- [macOS 本地开发](README-MAC.md)
- [CHANGELOG](CHANGELOG.md)：版本变化
- [TEST-REPORT](TEST-REPORT.md)：测试记录及环境范围
