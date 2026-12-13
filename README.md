# Resonance

**Personal Music Archive** — 面向个人音乐收藏的自托管 Web 播放器、音乐库与元数据管理工具。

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

使用普通用户运行单个 Waitress 进程（12 个线程）。曲库扫描、事件和扩展任务共享进程内状态。播放需要音乐目录的读取权限；文件整理、FLAC 写入和歌词保存需要对应目录及文件的写权限。

可信局域网内可以使用 HTTP 预览：

```bash
HOST=0.0.0.0 PORT=8080 COOKIE_SECURE=0 ./start.sh
```

手机访问 `http://服务器内网IP:8080`。HTTP 会明文传输密码、Cookie、Token 和媒体，请将这种模式限定在可信局域网，公网使用 HTTPS。

### 首次使用

1. 在首次启动日志中读取 `Username: admin` 与 `Initial password:`，登录并设置至少 8 个字符的新密码。
2. 进入「设置 → 音乐目录」，添加服务器上的绝对路径，例如 `/mnt/music` 或 `/Volumes/T7/Music`。多个音乐库根目录应互不重叠；NAS 及外置磁盘由操作系统负责挂载。
3. 配置封面优先级和同步歌词目录，点击「保存并扫描」。
4. 扫描完成后，在专辑、曲目或文件目录中选择音乐开始播放。
5. 在「设置 → 插件管理」中启用需要的扩展。

忘记管理员密码时，停止服务并备份 `DATA_DIR`，将 `auth.sqlite3` 移至受保护位置，再启动服务生成新的初始密码。保留音乐库数据库与 `.env`；首次密码日志应妥善保管。

## 音乐库与文件管理

### 浏览、搜索和索引

首页提供收藏、主创艺术家、专辑、曲目统计，以及最近添加、最近播放和聆听排行。最近活动按 Album ID 去重；最近添加按可用曲目的最近入库时间排列，最近播放按最后实际聆听时间排列。聆听排行支持最近 7 天、30 天及全部时间。

全局搜索（Cmd/Ctrl+K）在所有在线音乐库中查询艺术家、专辑与曲目。匹配使用 Unicode NFC、大小写折叠及关联 Metadata；艺术家别名参与搜索。搜索结果保留各发行和音源的独立身份。曲目、收藏、歌单等列表支持筛选和排序，并按页面保存浏览偏好。

文件目录查询实际文件系统，包含未索引文件及空目录。搜索可选择全部音乐库、当前音乐库或当前目录；全库搜索按音乐库独立显示结果和错误状态。打开搜索结果中的目录后，可在真实父目录与原搜索现场之间返回。所有文件操作使用结果所属的音乐库和相对路径。

顶部扫描按钮执行全库增量扫描，设置和目录菜单提供指定音乐库、目录及子目录的局部扫描。完整重扫强制读取 Metadata。扫描在后台运行，通过事件通道同步进度及索引变化；浏览器可以在扫描期间继续浏览。

索引使用文件大小、修改时间以及封面和音源规则特征检测变化。目录封面特征按目录复用。单文件读取失败时保留记录并标记失效；目录遍历失败或目录身份变化时停止根据不完整快照判断缺失。确认缺失的曲目标记为失效。重新挂载音乐库并扫描可恢复原路径记录。

### 文件路径与隐藏项

音乐库路径统一使用根目录 ID 和相对路径，所有音乐文件入口遵循同一隐藏项规则：**相对于音乐库根目录，任一路径段以 `.` 开头的文件或目录均排除**，包括 macOS AppleDouble `._*`、`.DS_Store` 和隐藏子目录。普通文件名中间的点（例如 `Album.v2`）正常使用。

扫描、目录浏览和搜索、校验、FLAC 管理、歌词匹配及 Album Organizer 遵循该规则。文件移动和重命名的计划只包含可见项目。隐藏项留在原位置；源目录含遗留隐藏项时保留对应目录，真正空出的目录会清理。操作期间系统生成的 AppleDouble 也不会成为独立的移动任务。应用自己的缓存、下载任务工作区和配置文件按照各自生命周期管理。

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
| Artist | 稳定人物 ID，使用演唱与主创关系 |
| Composer | 基于有效 Composer 的人物关系，复用同名 Artist Identity |

专辑日期用于显示和年份信息；同名、同主创、同音源且无不同发行 ID 的专辑可归为同一专辑。缺少专辑名称的曲目按单曲展示。音源优先从 mora、OTOTOY、Qobuz 的原始平台标签识别，其次读取最近上级目录第一个非空 `[...]` 标记，保留原文；未识别时为 Unknown。

艺术家默认显示 Album Artist 主创身份，「全部艺术家」同时纳入 Track Artist 参与身份。详情区分主创专辑和参与专辑；主创专辑具有多个发行类别分组时可按 Release Type 分组，分组偏好在当前浏览器记忆，其他人物或不满足分组条件的页面不显示分组且不清除偏好；收藏、曲目及播放按 Track Artist 关系查询。作曲家独立按有效 Composer 浏览作品，人物置顶状态按艺术家与作曲家角色分别保存。流派按有效 Album Genre 和 Track Genre 建立独立关系。

艺术家设置支持自定义分隔符、受保护名称和别名归并。真实多值标签优先解析，受保护名称保留原有边界；别名按 NFC、大小写折叠匹配并归入最终身份。身份归并保留资料，可选择头像及构图，解除别名可恢复源身份。规则保存后通过已有原始标签更新关系索引。原始音乐署名与专辑身份依照原始 Metadata。

头像支持上传 JPEG、PNG、WebP（最多 150 MiB、1 亿像素）、下载原图和删除。原图按 SHA-256 保存，列表使用 640px 展示图，详情图最长边 2560px。艺术家详情提供 Avatar / Banner 展示、裁剪焦点、模糊背景、全图预览及置顶。图片和展示设置随人物身份保存。

### 失效记录合并与清理

外部移动或改名会生成新路径身份，旧索引保留为失效记录。通过曲目菜单「合并记录」可将失效记录合并到确认存在的目标曲目；原文件仍可访问时受到保护。同一实际文件的 Unicode 或大小写路径别名可按索引与文件身份核对后归并。

| 数据 | 合并策略 |
|---|---|
| 曲目收藏、歌单、聆听记录 | 转入目标，重复歌单条目保留最早位置 |
| 入库时间、歌词偏移 | 保留较早入库时间，偏移冲突由用户选择 |
| `track_meta` | 字段及来源迁移，实际冲突由用户选择 |
| `album_meta` | 跨专辑最后一条旧曲目可选择合并专辑资料及收藏；其他情况保留旧专辑资料 |
| 商品 `identifiers` | 目标专辑关联保持原样，舍弃被清理旧专辑的关联 |
| `metadata_cache` | 平台商品级共享缓存，独立保留 |

显式合并旧专辑资料时，实际字段及来源冲突由用户决定。旧专辑仍有曲目或选择保留资料时，其原关联继续保留。原文件重新入库将成为独立曲目。

设置 → 音乐库索引 → 失效曲目支持搜索、按个人数据筛选、跨页多选及批量清理。一键清除处理已移除音乐库的失效记录或在线音乐库中确认缺失的文件；暂时离线和无法确认的文件需要用户单独处理。清理会永久删除相应个人数据及曲目外置元数据，最后一条曲目移除时还会清理专辑资料和收藏。执行前核对预览和确认范围。音乐文件与本设备下载独立于索引生命周期。

## 播放、收藏与歌词

### 播放与音质

播放器提供进度、暂停、切歌、队列、随机、循环、音量和浏览器支持的 Media Session。底部播放器与 NOW PLAYING 侧栏共享实际播放计划；侧栏可切换歌词和队列，拖动分隔线调整空间。播放详情包含封面、同步歌词、曲目信息、Track Credits 和 Signal Path。

在设置的「外观 → 播放进度条」中可选择普通或波形样式，默认普通，按当前浏览器保存。波形在底部播放器（桌面布局）及完整播放页面显示原始音源的时间振幅包络，桌面底部波形在原有播放器布局内根据可用宽度显示细振幅柱；完整播放页面使用独立的大尺寸波形。点击、拖动及键盘定位使用原有播放进度控制。开启波形后，服务端使用 FFmpeg、FFprobe 按需读取当前曲目，生成最多 512 个相对振幅点（按时间区间计算 RMS，保留声道能量），按源文件指纹缓存于 `DATA_DIR/cache/waveforms`。该缓存独立于转码缓存，音源变化时重新分析；普通样式不请求波形。分析期间、分析失败、依赖缺失及 Offline 工作区使用普通进度条。手机底部迷你播放器保留简洁的进度指示线。波形只影响显示，原始播放资源、音质与输出路径保持不变。

整组播放按当前全部筛选结果加载。大型曲库随机播放使用滚动批次（最多 100 首待播，剩余 20 首时补充），优先排除最近历史、当前与待播曲目；手动添加按实际队列顺序处理。队列及播放进度按浏览器保存，Online 和 Offline 分别恢复。

默认音质为 Original，以认证 HTTP Range 请求传输原始音频。可用转码档位由 `/api/quality-profiles` 提供，包含 FLAC 24/96、24/48、16/44.1 及 AAC-LC 320、256、128 kbps。转码需要 PATH 中的 FFmpeg、FFprobe；服务端按需生成完整音频文件，并按实际播放顺序预备下一首。低于目标规格的兼容音源使用直传；有损音源在 FLAC 档位保留原编码。首次转码需要等待准备完成，失败时显示错误。Safari 异步准备后可能需要再次点击播放。

转码缓存使用 `DATA_DIR/cache/audio`，默认容量 512 MiB、访问期限 24 小时，按 LRU/TTL 回收。当前播放和准备中的资源由短期租约保护，因此容量是回收目标，活动资源可暂时超出上限。

Signal Path 根据原始音源、实际播放资源和处理过程显示规格、编码、传输方式及设备首选采样率。设备采样率在播放启动前探测，当前会话复用结果；浏览器可观测范围限于媒体资源、播放状态和设备首选规格，DAC 实际输出由设备侧决定。

### 聆听统计

服务端记录在线实际聆听区间，暂停、缓冲及跳过的进度不计时。新会话累计实际播放至少 15 秒才进入聆听记录，首次提交须包含达到门槛的完整区间，之后的小批次仍正常追加。曲目时长超过 30 秒时累计播放 30 秒计为一次；较短曲目的计数门槛为曲长 90% 与 15 秒中的较大值。每个播放会话最多计一次，循环重播开启新会话。旧记录不删除，未计数且不足 15 秒的历史不进入首页最近播放和时长排行；已计数旧短曲保留。共享策略定义见 [`contracts/listening.json`](contracts/listening.json)。

聆听区间按 UUID 幂等提交。未达首次门槛的区间暂存于浏览器当前播放会话；切歌、结束或重置时放弃不足门槛的会话。已达标后约每 15 秒及暂停、切歌边界写入，未确认批次保留在浏览器等待重试。7 天及 30 天窗口按实际区间交集分配时长，播放次数归属首次达标时间。合作曲目为每位 Track Artist 计入对应时长，全局按实际播放区间累计。突然关闭浏览器可能丢失尚未提交的最近区间。

设置 → 播放 → 淡入淡出（默认关闭）为浏览器本地偏好：播放/恢复约 300 ms 淡入，暂停约 250 ms 淡出，手动切歌约 400 ms 淡出及 350 ms 淡入；使用同一音频元素的临时音量增益，不进行 Crossfade、不改用户设定音量。自然播完、Seek、音质切换及模式退出保持直接行为；不支持程序化音量的浏览器退化为直接播放。播放详情中资源不可访问时显示独立可重试状态行，不把读取失败误报为无歌词。此 UI 不改变扫描、失效清理或文件操作安全策略。

### 收藏与歌单

曲目收藏和专辑收藏独立保存。歌单支持创建、重命名、删除、添加、移除、批量管理和手动排序。临时筛选与排序用于当前播放或浏览，恢复自定义顺序后可编辑歌单顺序。批量添加检测重复曲目，导入则跳过重复项。

歌单与曲目收藏支持以下交换格式：

| 格式 | 内容与匹配 |
|---|---|
| JSON | `format`（`resonance.playlist` / `resonance.favorites`）、`name`、`tracks`；曲目字段为 `library_id`、`relative_path`、`title`、`artist`、`album` |
| M3U8 | UTF-8、服务器绝对路径、`#EXTINF` |

JSON 可选择路径匹配（音乐库 ID + 相对路径）或 Metadata 匹配（Artist + Title + Album，三项均非空，NFC、大小写及首尾空白归一化）；M3U8 使用绝对路径匹配。预览列出匹配、多候选及未匹配曲目，多候选手动选择。确认后按文件顺序导入有效选择，跳过重复。单次导入限 16 MiB、10000 首曲目。

### 同步歌词

在设置中配置同目录同名 LRC、独立歌词目录及优先级。独立目录使用 `ARTIST - TITLE.lrc` 文件名，支持 Unicode NFC 及大小写容错，歧义需手动处理。单个 LRC 内相邻两行时间戳相同且非空时，将第二行作为译文。支持 UTF-8/UTF-16 BOM、不同小数位时间戳及 `[offset:...]`。

歌词提供跟随滚动、点击跳转、译文切换和按曲目保存的时间偏移。正值提前显示，负值延迟，零清除校准；校准与 LRC 自带 offset 分开处理。在线歌词工具见 [NetEase Cloud Music Lyrics](#netease-cloud-music-lyrics)。

## 离线音乐

从曲目、专辑、歌单或目录菜单选择「缓存到浏览器」，指定下载音质。下载页管理任务及完成的音乐，完整音频、封面、歌词和曲目快照保存于 IndexedDB。下载任务在页面间继续运行，已下载或已排队的曲目自动跳过。删除操作作用于当前设备的下载文件。

使用顶栏图标在 Online / Offline 工作区之间切换。Offline 使用本地下载、队列和播放资源；切回 Online 时验证服务端会话。退出登录会撤销当前设备的离线访问资格，重新认证后可使用保留的下载。

生产构建提供自包含应用入口；在线使用 hash 路由，Offline 使用内存路由。准备主屏幕应用时，联网打开生产服务根地址，登录、下载音乐并进入 Offline，再从该根地址添加主屏幕图标。设置 → 播放缓存 → 更新离线入口可联网刷新应用。浏览器可能回收页面缓存和 IndexedDB，必要时重新联网或下载。Vite 开发模式适合功能调试，离线冷启动使用生产入口。

播放缓存与主动下载分开管理。默认使用 Range 206；选用完整音频缓存后，当前播放资源额外写入 IndexedDB，可在在线播放故障时从完成的本地副本继续。策略于下一次加载音频时生效。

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

日期字段使用完整 `YYYY-MM-DD`，曲目发行日期独立于专辑日期。Release Type 使用 Album、EP、Single、Compilation；Genre 与创作者支持多值 Token Input，单值版权、日期、ISRC 使用相应输入框。

`album_meta` 保存 `meta`、`sources`、`identifiers`；`track_meta` 按 Track ID 保存 `meta` 与 `sources`。来源包括标签（`tag`）、自定义（`custom`）和平台 ID。来源名称由扩展提供，未知来源直接显示其保存的 ID。字段定义统一来自 [`contracts/metadata.json`](contracts/metadata.json)。

有效曲目 Metadata 优先使用保存的外置值（包括显式空值），再读取相应原始标签。移除覆盖恢复原始标签；Composer 与 ISRC 可主动采纳标签推荐值，保存时统一采纳本次编辑中已查看的非空推荐值，切换字段或页签保留待采纳状态。显式编辑、移除和清空优先。其他支持的曲目标签可明确采纳；仅查看不自动保存。缺少原始标签时不生成清空覆盖。曲目 Genre 独立于专辑 Genre；专辑缺少外置 Genre 时汇总可用曲目的原始 GENRE。

创作者取对应固定字段（COMPOSER、LYRICIST、ARRANGER、PRODUCER），保留结构化多值，普通字符串使用统一分隔规则（包括 `/`）及受保护名称。按 NFC、去除首尾空白和大小写折叠去重，保留来源拼写。手动 Token Input 保留用户确认的名称边界。ISRC 校验 12 字符标准编码，标签优先采用 mora 原始 UUID `93A74BEA-CE97-5571-A56A-C5084DBA9873`，其次 ISRC。

专辑详情展示有效 Genre、音源、音质、介绍、日期、Release Type、曲目总数、时长及版权。Track Credits 展示 Primary Artist、有效创作者、Record Label 和 Copyright；版权展示按曲目外置、专辑外置及原始 COPYRIGHT 回退。有效 Composer 与 Genre 用于作曲家及流派关系索引。

### Online Metadata Manager

#### 获取与关联

平台商品关联集中管理当前专辑的外部商品。输入关键词或使用专辑名、专辑艺人、专辑艺人 + 专辑名快捷输入；标题栏的一键搜索并行查询启用的核心来源。各平台保留独立搜索结果和预览，可通过链接、ID 或缓存读取商品，主动刷新在线响应。 各平台的交互式搜索与商品获取统一使用 120 秒的前端等待上限，超时后可重试。原始元数据可展开、复制完整 JSON/JSONP 或下载。窗口底部固定显示关联操作，搜索结果在内容区滚动。

明确点击「保存关联」或「解除关联」会立即提交关联操作。已有字段及来源随用户编辑独立保存。普通字段获取只填充当前草稿；点击编辑器保存时，字段与随草稿更新的关联原子提交。同一草稿可采用不同商品的字段，关联以最近确认的商品为准。显式更换或解除关联清除对应待提交关联，保留草稿字段。保存时核对实际修改平台的关联快照。

获取本页按字段的来源获取规范处理当前页签。已有可用关联时直接获取，缺少关联的平台跳过并汇总结果；所有相关平台均无关联时打开关联窗口，确认所需平台后继续获取。单字段获取可选择任一支持字段的来源。

#### 来源获取规范

Online Metadata Manager 设置提供「来源获取规范」「Providers」与「Qobuz 连接设置」。每个字段配置按优先级排列的来源数组，可增删、调整顺序或恢复默认；空数组表示仅手动获取。默认顺序：

| 字段 | 专辑 | 曲目 |
|---|---|---|
| Description | Qobuz → Apple → mora | — |
| Release Date | Apple | Apple |
| Copyright | Apple | mora |
| Record Label | mora | — |
| Genre | Apple | Apple |
| Release Type | Apple | — |
| ISRC | — | Apple |
| Composer / Lyricist / Arranger / Producer | — | mora |

标签（Tag）可手动选择，也可加入专辑 Genre 和曲目 Composer、Lyricist、Arranger、Producer、Genre、ISRC 的来源获取规范；不自动改变默认或已保存的顺序。Tag 直接读取索引中的原始标签，无需商品关联、在线连接或商品缓存。缺少标签时允许后备来源，不以空标签清除已保存值。Composer、ISRC 未保存时仍按原规则判定待补全；其余已有有效标签仍按原规则判定已提供。

自动获取按当前保存的顺序使用支持字段的来源；在线核心来源要求可用商品关联，缓存批量补全还要求有效在线缓存。已取得有效值后保存其实际来源。网络错误、平台不支持、字段缺失和未匹配分别反馈；缺失候选可继续尝试后备来源。

已匹配曲目的 Composer、Lyricist、Arranger、Producer、Genre、ISRC 确实缺少字段时，采用结果可保存显式空覆盖。Track Copyright、Track Release Date 及专辑字段采用有效非空候选；未匹配、请求失败或未选择的有效值保留草稿。采用商品及关联时检查原始标签 ISRC 与平台 ISRC，两侧均有效且不一致时需要确认。

#### Provider 字段映射

| Album | Apple | mora | Qobuz |
|---|---|---|---|
| Description | `editorialNotes.standard` | `packageComment` | `description` |
| Release Date | `releaseDate` | `dispStartDate` | `release_date_original` |
| Copyright | `copyright` | `master` | `copyright` |
| Genre | 英文 `genreNames` | — | — |
| Record Label | `recordLabel` | `labelcompanyname` | `label.name` |
| Release Type | 标题与 `isCompilation` | — | — |

| Track | Apple | mora | Qobuz |
|---|---|---|---|
| Composer | `composerName` | `composer` | `composer.name` |
| Lyricist | — | `lyrics` | — |
| Arranger | — | `arranger` | — |
| Producer | — | `producer` | — |
| Genre | 英文 `genreNames` | — | — |
| Copyright | — | `master` | `copyright` |
| ISRC | `isrc` | — | `isrc` |
| Release Date | `releaseDate` | `startDate` | `release_date_original` |

Apple Catalog 固定使用 JP storefront，日文与英文响应分别缓存。曲目部分返回时按实际有效 Song 资源提取，缺失曲目留白，商品声明总数独立保留。英文曲目 Genre 通过 Apple Song ID 关联；Genre 默认选中首个非 Music 根类别，可手动增删。Release Type 根据 Apple `isCompilation` 和标题后缀决定，Compilation 优先，其次 Single、EP，其余有效标题为 Album。版权保留原文。

Qobuz 商品搜索使用账号所属市场的综合目录，合并专辑及曲目所属商品；结合本地专辑艺人查询发行目录，补充相关版本。艺人搜索可查看其发行商品，目录查询支持分页，候选按商品 ID 去重。商品预览使用所选商品的完整响应。

OTOTOY 是专辑介绍补充来源，在 Description 单字段获取窗口手动使用。读取商品页 Open Graph 字段及曲目 API 数据，保存结构化原始响应供预览和缓存。补充来源与核心自动获取流程分别管理。

#### 曲目匹配与商品标记

在线曲名、原生曲目 ID、碟轨位置、时长与原始 ISRC 共用曲目字段映射。商品搜索及详情使用统一的商品展示字段；平台适配器解释原生响应并提供商品身份、实际曲目列表及规格，详情由公共投影生成。声明曲数与返回曲目数量按来源语义处理，保留全部商品编号和原始响应。公共商品面板共用商品信息展示组件。用户 Provider 配置的匹配路径和可采纳元数据字段分别按各自规则生效。单次商品读取、单字段或批量获取、批量补全计划内，同一商品响应及同一 Provider 映射共享已解码的响应和按需提取的曲目事实，供商品匹配、专辑及曲目字段获取、ISRC 比较使用；原生预览的解码结果仅在解码规则相同时复用，配置指定的不同解码、字段校验、附加资源与各自的匹配规则独立处理。商品标记与曲目字段获取共享本地原生身份、碟轨位置和有效 ISRC 证据的提取能力。在线专辑和曲目日期字段接受有效的完整日期时间，按原始日历日期规范为 YYYY-MM-DD（不做时区转换、不替换日期字段）；保存字段仍使用原有校验。音频规格比较复用共同的数值比较能力，保留平台原有的必需证据、单位转换及缺失值规则。

曲目元数据匹配使用一对一关系。唯一可信平台曲目 ID 或唯一一致 ISRC 可识别曲序变化；弱匹配依据唯一碟号、曲号及有效时长（3 秒容差），缺少时长时使用同位置曲名及无 ISRC 冲突的证据。连续跨碟曲号可换算为碟内曲号。原生 mora 身份使用 UUID 与曲目级 materialNo。部分商品可使用唯一曲名与有效时长辅助识别曲序；歧义候选保持未匹配。

商品搜索与预览的 **Best Guess / Exact Match** 标记评估商品身份，和字段提取使用的曲目匹配是两个层级。商品匹配共用原生身份一对一配对、原生身份优先的判定及候选消歧；平台提供各自可用的商品证据、音频规格和原生身份。Apple / Qobuz 搜索在曲目响应不完整时读取对应缓存，已知冲突阻止弱证据匹配。

- mora Best Guess 要求唯一符合专辑名称、专辑艺人、曲目数量与音频规格的商品；Exact Match 验证同平台曲目 materialNo、原始来源及规格等身份依据。
- Apple / Qobuz 的完整商品 Best Guess 要求专辑名、艺人、曲目数量与位置结构一致，至少一首原始 ISRC 一致，可比较的 ISRC 和时长均无冲突；缺少一致 ISRC 的曲目使用标题与时长验证。Qobuz 另核对逐曲位深及采样率。完整商品证据用于严格验证，摘要仅在相应条件满足时用于判断。
- Exact Match 采用同平台原始商品及曲目身份的一对一证据，检查时长、规格、ISRC 冲突，可识别部分购买的发行。
- Apple / Qobuz 的全部本地曲目具有同一有效 UPC 时，可用其消除多个 Best Guess 候选的歧义；mora 摘要匹配要求唯一候选。同等 Exact Match 候选保持未标记。商品预览可依据完整结果修正搜索标记，采用商品仍由用户确认。

#### 批量补全

EXTENSIONS → 批量元数据补全。主筛选为可补全、未处理、已处理、全部专辑；可补全表示存在可执行的缺失字段补写。未处理表示仍有缺失字段，且没有可用商品缓存或非空的已保存目标字段（包括手动、Tag 和在线补全结果）；仅有关联、原始标签或空覆盖不构成处理证据。已处理表示当前没有可补写字段，且已有可用缓存、已保存目标字段或字段齐全。未处理可与 Tag 可补全重叠；缓存读取或 ISRC 比较失败独立提示，不归入正常未处理或已处理。字段缺失数量及明细仍按原有规则展示。处理状态依据当前证据，不记录操作历史。保留平台缓存状态、读取失败提示及跨页多选。检查项与四个处理进度 Tab 同级，通过公共下拉 Tab 切换 Partial、ISRC 不一致和原商品差异视图；检查视图面向全部专辑，并可与搜索叠加。Partial 沿用本地可用曲目数与核心来源缓存总数判断。ISRC 不一致保留标签与已保存、平台间及全部三个子筛选，默认标签与已保存。原商品差异仅检查同源 mora / Qobuz 已关联商品的缓存，按商品身份差异、音频规格差异、曲目未匹配分组；同一曲目的身份及音频规格差异集中在音频规格分组，明细展示双方实际值。mora 优先按原始 UUID 标签与唯一 materialNo 配对，发行编号 distPartNo 的变化不构成身份差异。仅在商品曲目表身份完整且唯一、声明曲目数量一致（如有声明）时，对缺失的本地唯一 materialNo 使用归一化曲名及已知时长进行双向唯一的辅助配对；已由原生身份占用的曲目不再参与配对。无法可靠配对时显示曲目未匹配。允许本地仅购买部分曲目；辅助配对仅用于诊断，不改变商品搜索匹配与元数据补全。AAC 不比较位深，Qobuz 逐曲最大规格只用于确认较小上限冲突，不使用专辑最大规格冒充曲目规格。mora 曲目规格优先，缺失或零值仅从兼容交付格式的商品规格补足；明确不同格式不混用规格。无可靠证据不报告确定差异，不联网、不写入。Provider 配置、实现或缓存解析故障显示读取失败。配置缺失的已关联来源保留原始记录，其中来源获取规范明确引用的来源显示错误列，其余不可用关联在专辑行单独展示，不进入自动补全。ISRC 比较按来源独立执行；比较失败的商品仍显示已缓存，并显示失败原因，暂不用于补全写入，其他来源可继续补全。原商品检查失败独立报告，不影响写入计划或签名。检查失败总数不受当前筛选影响；「查看全部专辑」清除主筛选限制、检查项和搜索条件，以便查看失败原因，保留已选专辑。

补全使用已关联的原始缓存、原始标签及来源规范，预览展示计划写入字段、值、来源与缺失原因。保留已有外置值，包括显式空值；Composer 和 ISRC 以外置字段是否已保存判断补全范围。写入前核对预览和实际相关状态，并对选定字段涉及的 ISRC 冲突确认。每张专辑独立事务提交，停止任务保留已完成结果。

#### 商品缓存与持久化

标准曲库索引与 Organizer 文件扫描共用音频字段提取；本地商品上下文复用统一曲目字段、原始标签分组和身份汇总。音源适配器声明原生身份及提取规则，公共上下文在统一的 `native` 证据集合中汇总；商品原生证据名称与已有 Provider 配置引用保持不变。曲库索引读取显式数据库字段，消费者保留各自的业务策略。本地音源识别和平台原始标签身份解析独立于在线 Provider；整理目录的本地扫描与预览无需初始化在线商品服务。在线平台能力按需加载。共享 Catalog / Provider 负责平台查询、解析、匹配及原始响应缓存。原始 JSON/JSONP 保存在 `DATA_DIR/library.sqlite3` 的 `metadata_cache` 表，主键为 `provider + product_ref + scope + locale`；缓存按商品、连接范围和语言隔离，响应与校验信息一起更新。Downloader 商品预览也使用共享缓存；历史下载任务的原始证据可按准确商品身份复用。

`album_meta.identifiers` 保存当前确认的各平台商品身份（Apple ID 与 JP storefront、mora 商品 URL、Qobuz ID 等）。关联解除保留已保存字段及来源。完整文件迁移保留专辑关联；两个同平台商品冲突时目标关联优先，其他无冲突关联随完整专辑迁移。失效曲目合并采用前述独立归并规则。平台缓存本身与本地曲目、专辑 ID 分离。

### 自定义 Provider

Provider 配置位于 `DATA_DIR/extensions/catalog/providers/*.json`，内置预设见 [`backend/extensions/catalog/presets/`](backend/extensions/catalog/presets/)。修改配置后在 Providers 页签重新加载，`enabled: false` 停用对应来源。无效配置或重复 Provider ID 仅隔离受影响来源，并在 Providers 页签报告对应文件错误；不会覆盖用户配置。有效配置的启用状态仅表示配置状态，不预判全部实现是否可用。已安装的有效配置独立于出厂预设；仅在调用对应能力时加载实际实现，导入失败报告该能力的配置错误，其他独立能力不受影响。公共身份及发行类型解析无需加载在线客户端。Python 商品 Handler 接收 Catalog 服务、Provider 配置、商品 URL、本地上下文及缓存读取参数；调用签名错误属于配置错误。修复配置后重新加载。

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

声明式来源共用商品匹配、曲目对应及录音证据比较。`matching.localProductTag` 与 `localTrackTag` 可声明本地原生商品和曲目标签，标签名称使用归一化的小写键；原生身份完整匹配可标记 Exact Match，完整 ISRC 与曲目证据按公共规则判断 Best Guess。音质匹配通过 `remoteTrack.bits`、`rate`（Hz）、可选 `channels` 映射曲目规格，搜索摘要可映射对应最大值和曲数。已有完整缓存用于搜索匹配，不额外请求每个搜索结果的详情；缓存证据冲突时不回退到仅凭摘要的猜测。ISRC 字段映射同时供录音证据与字段获取使用。连接设置由来源 Handler 声明，并由所属前端设置组件提供。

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

音频完整性检查和 mora 标准标签检查从专辑或目录菜单进入，按完整专辑或指定目录及其子目录选择已索引的可用曲目。报告提供进度、结果筛选、搜索、分页和诊断详情。关闭或取消检查时终止当前扫描。

- **Integrity**：FLAC CLI `flac -t` 在同一次解码中检查音频帧和 STREAMINFO PCM MD5，每批最多 64 首。缺少 CLI 时仍检查文件头，并将音频数据校验标记为待确认。
- **mora**：根据原始 UUID 标记值 `10006001` 判断适用曲目，检查两套完整 22 字段有序模板、Padding 及 `0 → 4 → 6 → 1` Block 布局。Padding 规则为 40 bytes，或基数 8244、8258、8288、8302 加 `18 × floor((total_samples-1)/(10 × sample_rate))`。实际期望值与差异在报告中展示。FLAC Manager 的 Structure Validation 共用这套规则。

### Apple Music Artist Artwork

通过艺术家头像菜单进入，搜索艺术家或输入 Apple Music 艺术家／专辑链接、指定尺寸的 Apple CDN URL。选择并预览图片后按目录声明的尺寸下载原始 PNG；直接 CDN 地址使用指定尺寸，未知尺寸的公开页面仅提供预览。默认 JP，可在该图片工具选择其他地区。使用可选 `AM_DEVELOPER_TOKEN` 或 Apple Music Web Token。图片查询地区独立于 Online Metadata Manager 的 JP Catalog。

### Qobuz Downloader

在插件设置填写 App ID、App Secret 和 App Token；App ID 与 Secret 候选可通过获取按钮读取当前 Web Player 配置。目录查询使用 App ID 与 Token，音频下载需要配套 Secret 及有效完整音频授权。

Qobuz 网络访问需要可选依赖：

```bash
.venv/bin/python -m pip install 'requests[socks]>=2.31,<3'
```

连接配置由 Downloader 与其他 Qobuz Catalog 使用者共享，保存在 `DATA_DIR/extensions/qobuz/settings.json`，文件权限 0600。Secret 和 Token 为服务端私有凭据，应妥善保护数据目录。代理支持 HTTP / SOCKS5（如 `socks5h://127.0.0.1:7891`），留空继承进程代理环境。测试连接检查目录响应；正在执行的任务使用启动时的连接配置。

使用流程：输入专辑 URL 或 ID → 预览并选择曲目、Format 6/7/27（默认 27）→ 下载 → 确认标签、目标音乐库、目录及文件名 → 写入标签并保存。任务后台串行执行，支持暂停、继续、新建排队任务及查看历史记录。服务重启后未完成下载保持暂停。

默认目录形如 `Artist - Title (Year) [Qobuz] [FLAC 16-44]/01-Title.flac`，使用实际音频规格，多碟保留 CD 子目录。标签使用规定的字段顺序、Vendor、PERFORMERS 和 8192 bytes Padding。目标目录冲突时停止发布。发布成功可进入目录或扫描索引。

任务工作区 `DATA_DIR/extensions/qobuz/tasks/<task_id>/` 位于音乐库之外，保存任务状态、`.evidence` 原始响应、封面、`qd.log` 及 `.work` 原始音频。发布成功并保存任务状态后按清理设置处理原始下载。写入失败保留原件；发布中断后核对目标目录再重试。

### Album Organizer

文件目录菜单中的「整理目录」递归读取实际 FLAC Vorbis Comment 与 STREAMINFO。以专辑目录、Album Artist 和 Album 分组，保留 CD 子目录及文件名。默认目录命名：

```text
AlbumArtist - Album (Year) [Source] [FLAC Bits-Rate]
```

44.1 kHz 简写为 44；混合规格使用 `16-44+24-48` 等组合。来源和年份由标签规则提取，来源不一致或未识别时手动确认。规则支持 Equals、Starts with、Contains、URL Host，按第一条匹配结果处理，用户可增删排序。设置位于 `DATA_DIR/extensions/organizer/settings.json`。OTOTOY 使用 YEAR，Qobuz 与 Amazon Music 优先 ALBUMRELEASEDATE 后 DATE。

年份也可通过共享 Catalog 查询 mora、Apple JP 与 Qobuz，复用已确认商品及缓存。确认采用日期后生成源文件及目标路径预览；修改来源、年份或目录名需重新预览。

执行按专辑进行，使用共享文件迁移事务；归属明确的同名 LRC 随曲目移动，外置封面复制到目标。其他附属文件保留原处。已经位于同一实际目录项的文件标记为无需移动。确认计划、进度及结果保存在 Organizer 的 `last-plan.json`、`last-job.json`，普通失败回滚当前专辑，已完成专辑继续保留。进程中断时按记录核对实际文件。

### NetEase Cloud Music Lyrics

在同步歌词页进入在线搜索，默认关键词为原始 `ARTIST - TITLE`。预览网易云结果的完整双行 LRC，选择「仅本次使用」或「保存并使用」。保存使用配置中已存在、可写的独立歌词目录；同名文件需要确认覆盖。手动检查更新使用当前 LRC 中的 `song_id` / `version` 和远端版本。

临时歌词由共享歌词会话显示；保存的 LRC 遵循本地歌词优先级。时间偏移独立保存。停用插件后恢复本地歌词来源。

### FLAC Manager

在曲目、专辑、目录或曲目信息菜单选择「管理 FLAC」，查看及编辑原生 FLAC Metadata Block。支持有序 Vorbis Comment、Vendor、Picture、Padding、Block 增删与排序，STREAMINFO 只读；公共结构读取可返回多个 Vorbis Comment Block，编辑入口拒绝此类结构，完整性检查报告格式异常。Computed Information 提供按需校验，mora 插件提供 Structure Validation。

每次最多选择 100 个已索引、可访问的原生 FLAC 文件。批量 Block 编辑要求 Block Code 序列一致，批量标签编辑要求字段大小写及顺序一致。编辑草稿后通过 Review & Save 检查实际差异，再明确确认写入。

保存时创建同目录临时副本，验证 STREAMINFO、未修改的非 Padding Block 及压缩音频帧，验证后逐文件原子替换。Padding 保存为末尾单块，删除全部 Padding 时长度为 0 bytes；预览显示实际布局。硬链接文件拒绝替换。批量保存逐文件完成，中途失败报告已保存与未保存文件；建议写入前备份，特别是依赖 ACL、所有者及特殊扩展属性的收藏。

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

音乐库创建时间、曲目首次入库时间、专辑最早及最近入库时间以 UTC Unix 毫秒保存。普通扫描、标签编辑及确认的文件迁移保留入库时间；失效记录合并保留较早时间。文件 mtime 用于变化检测。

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

```text
backend/                   Flask 应用组装与启动
backend/core/              通用身份、文本、SQLite 连接与事务、JSON 持久化及事件
backend/api/               集中 HTTP Controller 与 Blueprint、公共 HTTP 边界
backend/security/          认证规则、凭据 Repository 与独立 Schema
backend/library/           曲库协调、配置、扫描、文件操作、跨域读模型
backend/library/tracks/    曲目 Service、Repository、Schema、索引与失效维护
backend/library/albums/    专辑 Service、Repository、Schema
backend/library/artists/   艺术家 Service、Repository、Schema、身份索引与规则
backend/library/home/      首页活动和聆听聚合读模型
backend/library/discovery/ 搜索、流派查询、来源和曲库统计读模型
backend/library/indexes/   流派与作曲家派生索引、刷新与持久化
backend/metadata/          元数据业务规则、Repository、Schema 与契约
backend/media/             播放资源、音频分析、封面与歌词，歌词偏移持久化
backend/collections/       歌单、收藏、聆听各自的 Service、Repository、Schema；跨集合交换和引用协调
backend/web/               前端资源服务与离线 Shell
backend/extensions/        扩展业务与共享 Catalog / Provider
frontend/src/main.js       应用挂载、路由及工作区生命周期组装
frontend/src/app/          应用壳、集中路由、导航、会话及工作区契约
frontend/src/core/http/    HTTP 请求、查询参数及认证错误处理
frontend/src/shared/format/ 独立于网络的媒体显示格式
frontend/src/shared/ui/    通用 UI 原件及交互辅助
frontend/src/shared/styles/ 主题及全局样式
frontend/src/features/     曲库、目录、首页、搜索、集合、元数据、设置、播放及离线领域
frontend/src/extensions/   通用扩展宿主、声明契约及各插件私有实现
contracts/                 前后端共享字段、挂载及操作定义
tests/                     后端与跨模块回归测试
frontend/tests/            前端单元测试
```

后端 HTTP Controller 集中在 `backend/api/`，按曲库、曲目、专辑、艺术家、歌单、收藏及媒体等职责分别注册 Blueprint；应用入口负责组装与注册，业务服务及持久化逻辑按所属领域组织。曲目、专辑、艺术家读模型、歌单、收藏和聆听记录分别归入所属领域：Controller 处理 HTTP，Service 负责业务规则、投影和事务，Repository 使用调用方连接执行查询与写入，Schema 定义所属表及索引。曲目索引、扫描、失效维护、文件操作与艺术家身份索引保留专门的业务流程，数据访问归入所属领域的 Repository；艺术家头像及展示设置由艺术家领域持久化，媒体服务负责图像文件和展示规则。专辑与曲目元数据共享领域 Repository，歌词偏移拥有独立持久化边界。首页、搜索、流派查询和曲库统计采用专用跨领域读模型，保留批量查询及一致的事务快照；流派与作曲家派生索引的刷新规则、数据访问和 Schema 分离。认证使用独立数据库及凭据访问层；Provider 缓存由扩展持久化层管理，仅在需要时初始化。跨集合交换与个人数据引用协调共享事务，不重复实现收藏或歌单写入。曲库及集合共用 SQLite 事务入口和曲库操作锁，跨领域写入沿用调用方的事务连接。常规 Controller 与核心服务显式接收所需依赖，共享数据库、操作锁及事件总线；业务查询以领域筛选参数进入 Repository，SQL 条件、排序及查询投影由持久化层组织。跨领域工作流通过曲库协调入口共享事务和服务。标准曲库负责索引、有效元数据、个人数据、文件事务及资源读取；通用扩展宿主负责注册、启停、挂载和 Dispatch。 插件专用的数据投影及查询由所属插件的 Repository 管理；标准曲库不静态依赖可选插件实现或其专用 Provider。Online Metadata Manager 负责在线获取策略、关联管理及草稿的在线提交，标准编辑器负责通用字段与保存。共享 Catalog / Provider 负责平台请求、映射及缓存。播放器核心负责 Audio 生命周期和队列，共享歌词会话负责歌词及临时覆盖；在线和离线通过各自资源策略接入。

前端入口 `main.js` 负责挂载生命周期，`app/router.js` 集中声明标准路由并接收已注册的扩展路由；离线功能仍从原构建入口接入工作区。页面、业务组件、领域状态及辅助函数放在所属 `features/` 模块中。`shared/` 和 `core/` 不依赖应用、业务或插件实现；标准功能只通过通用扩展宿主契约访问插件。保留相对 import，不使用旧路径转发模块。`app/App.vue` 负责会话、扩展与共享上下文组装，`app/shell/` 管理登录表单、导航、顶栏与播放侧栏。搜索缓存和侧栏状态由应用生命周期持有，视图隐藏或重建不会重新创建会话。领域页面负责渲染和交互组装，所属状态模块负责查询、分页、取消与滚动恢复等生命周期；曲库的列表与操作、目录的浏览/搜索与菜单及布局分别维护。目录文件行和艺术家别名编辑使用显式组件输入、事件及页面持有的状态。HTTP 请求与媒体时间、曲长、音质显示格式独立维护，显示格式不依赖网络或业务 Store。歌单请求、选择与编辑状态由 `collections/playlist-page.js` 持有；设置保存与归并确认、密码及退出登录分别由 `settings/settings-page.js` 和 `settings/admin-settings.js` 管理。元数据编辑的曲目草稿及扩展编辑校验保持在元数据领域，编辑会话拥有暂存、提交及取消生命周期。Playback 的 Now Playing、队列、Credits、Info、Signal Path 面板通过明确的输入与事件协作，页面持有资源、歌词同步及导航上下文；浏览器媒体状态和系统媒体控制由播放领域的独立模块负责。`queue-state.js` 维护队列状态、顺序、增删移动、随机循环与恢复规则，`rolling-queue.js` 维护滚动随机的补充及历史裁剪策略，均不依赖浏览器音频对象或响应式框架；`resource-lifecycle.js` 管理资源准备、请求代次、挂载、过期结果释放及缓存替换。Player Store 协调同一个浏览器音频对象、播放意图、队列、媒体事件及持久化。移动导航的更多标签由 `app/shell/more-navigation.js` 管理最近子页面、主内容区或页面声明的独立内容面板及菜单滚动位置；在线与离线偏好独立，不保存页面数据或插件凭据。应用顶栏的返回和前进按当前路由实例内最近的有效访问去重，浏览器原生历史不变。插件管理中的 Qobuz Downloader 设置入口通过现有扩展设置挂载点复用原连接弹窗。产品版本以 `frontend/package.json` 的 `version` 为来源，界面在构建时读取；开发补丁编号仅用于变更记录和增量交付，不是产品版本。

后端发现实际存在的 `backend/extensions/<id>/extension.json` 与同目录 `service.py:create`；前端对应 `frontend/src/extensions/<id>/index.js`。声明仅包含固定 `id`（必须等于目录名，snake_case）、非空显示 `name` 和展示 `order`。显示名可修改，重启后端并重新构建前端后生效；ID 与目录为固定代码契约。启停状态按固定 ID 保存于 `DATA_DIR/extensions.json`。调整插件显示名称不改变功能数据目录、Provider 身份、商品缓存及私有功能挂载。物理移除插件实现及声明后，重启后端并重新构建前端，宿主按剩余声明注册；没有插件时不显示空插件管理面板。共享依赖仍由使用它的插件保留。公共挂载及设置操作定义见 [`contracts/extensions.json`](contracts/extensions.json)，Catalog 私有字段状态及操作定义见 [`backend/extensions/catalog/contract.json`](backend/extensions/catalog/contract.json)。扩展私有挂载由所属扩展管理。单个扩展初始化失败独立报告，其他服务继续运行。源码部署需包含 `contracts/` 和所安装插件的声明。

### 认证与 API

Web 使用单管理员账号 `admin`，密码以带随机盐的 PBKDF2-SHA256（600000 次迭代）存入独立数据库。Web Session Cookie 使用 HttpOnly、SameSite=Strict，生产 HTTPS 下启用 Secure，默认有效期 30 天。修改密码撤销旧会话。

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

扩展管理使用 `GET /api/extensions`（可用 ID）、`GET /api/extensions/manage` 及 `PUT /api/extensions/manage/<id>`（`{"enabled": true}`）。业务操作统一通过 `POST /api/extensions/dispatch`，请求为 `{extension, action, params}`，成功返回 `{ok: true, data}`，错误返回 HTTP 错误状态及 `{ok: false, error}`。公共客户端的目标扩展与操作 Headers 用于注册检查及请求体上限，正文目标应一致。默认请求上限 1 MiB；FLAC Manager preview/save 为 32 MiB。

SSE 使用同源认证，`snapshot` 同步当前状态，`scan.state` 及 `library.changed` 通知进度和索引刷新。服务端每 25 秒发送保活，最多 4 条 SSE 连接；达到上限客户端退避重连。页面断开后后台扫描继续，重新连接同步已提交状态。

### 测试

在项目根目录执行：

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
```

```bash
node --test tests/*.mjs frontend/tests/*.js
```

```bash
cd frontend && npm run build
```

使用隔离临时音乐库测试扫描、文件事务及标签保存。安装 FFmpeg 和 FLAC CLI 可覆盖音频相关用例；浏览器与设备行为在实际部署环境验证。

- [macOS 本地开发](README-MAC.md)
- [CHANGELOG](CHANGELOG.md)：版本变化
- [TEST-REPORT](TEST-REPORT.md)：测试记录及环境范围
