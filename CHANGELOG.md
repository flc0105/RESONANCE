## 0.2.0 — 开发补丁 441

- 音乐库维护移除平台商品关联的展示、选择及个人数据判定。元数据服务统一处理专辑合并和文件整理中的关联转移，同平台保留目标商品。
- 曲库集合查询按字段读取所需数据，已保存值通过元数据接口投影。流派复用已有索引，分类分页和随机抽样各自只计算一次命中集合。
- 首页直接统计音频规格，按字段路径提供可用的分类链接。分类配置统一使用 `path`，曲目仓储通过上层传入的筛选条件取样。

## 0.2.0 — 开发补丁 437

- 音源规则重判只记录待处理的旧专辑到新专辑关系，不再在扫描结束时自动搬迁专辑资料；音乐库维护新增专辑页，用户预览并确认资料归属后再转移。
- 待处理关系保存目标专辑及旧专辑显示快照，兼容已有 v436 关系记录；关系随曲目后续重判更新。旧专辑仍有曲目时禁止转移，拆分时只能选择一个目标，目标记录失效时可手动搜索现存专辑。
- 待处理专辑资料受到失效清理保护。元数据字段冲突和同平台商品关联冲突分别由用户选择；不同平台及单边商品关联全部保留，收藏沿用较早时间。
- 曲目精细合并复用统一 Album 资料转移能力，补齐商品关联及冲突签名；文件位置移动继续保留既有目标商品关联优先规则。

## 0.2.0 — 开发补丁 436

- 曲库扫描和 Organizer 共用根目录的音源契约，修改后重启并重扫即可更新既有曲目。
- 增加专辑、文件、音源和有效署名字段，支持带标点和空格的 Credits 职责。专辑规格使用实际存在的位深和采样率组合。
- 分类设置支持通过字段路径配置可选分类，并以相同的命中关系驱动计数、详情和随机播放。

## 0.2.0 — 开发补丁 435

- Album Organizer 直接使用平台商品日期和录音证据，外置元数据字段的启停不再影响整理年份。
- 新增曲库有效值、保存值、索引事实和原始标签的只读契约。作曲统一优先 Credits 中的 Composer，再取同名标签。曲目流派依次读取曲目保存值、标签和专辑有效流派。
- 普通专辑卡片、详情和分类共用有效发行年份。目录名称不再参与推断，缺失年份留空。

## 0.2.0 — 开发补丁 434

- 外置元数据的启用和显示统一由 `contracts/metadata.json` 中的字段声明决定。移除四个创作者字段的特殊限制，编辑、曲目信息、分类、来源设置和批量补全共用一份字段列表。
- 移除声明后，保存或清空其他字段仍保留停用字段的值和来源。恢复声明即可重新使用。

## 0.2.0 — 开发补丁 433

- 外置元数据契约改用标准 JSON，编辑与曲目信息共用中文标签和字段顺序。三个 `track_*` 动作沿用既有存储键。
- Tag 通过来源获取规范启用。四个旧外置创作者字段保留数据和批量补全，普通界面及索引使用公开字段或相应的原始标签。
- 隐藏外置 ISRC 时，平台商品匹配仍可使用自身的识别证据。

## 0.2.0 — 开发补丁 432

- 由服务端读取可注释的专辑和曲目元数据契约，统一编辑、读取、分类查询、来源策略、Provider 映射和补全。
- 手动保存、批量补全及清空按字段写入，保留未声明字段的已存值和来源。关系索引随服务重启按当前字段重新计算。

## 0.2.0 — 开发补丁 431

- 恢复 v427/v428 的 Genre 图例悬停样式（色点原有轻量光圈及文字颜色反馈），保持 v430 扇区亮度效果及无背景图例；其他交互和布局不变。

## 0.2.0 — 开发补丁 430

- 精简首页 Genre 悬停样式：仅保留当前扇区亮度与对应图例文字颜色反馈，移除饱和度、描边、阴影和图例背景；保留原有提示、点击和布局。

## 0.2.0 — 开发补丁 429

- 修正首页 Genre Tooltip 光标：通过共享 Tooltip 的锚点光标属性设置普通箭头，避免多根节点组件的外层 class 无法覆盖内部锚点；当前流派扇区使用更明显的单项高亮，图例同步反馈，其他扇区不变。

## 0.2.0 — 开发补丁 428

- 修正首页 Genre 环图悬停反馈：只高亮当前扇区，不再对其他扇区统一降低透明度；通用 Tooltip 锚点在该图表上恢复普通箭头光标。环图与图例仍共用单一选中索引，图例点击跳转保留。
- 专辑 List 模式的 BookOpen 明确使用与 Table 相同的 1.6 SVG 线宽；Table 模式未改。新增回归测试覆盖单扇区选中、图例同步、普通光标及列表图标线宽。

## 0.2.0 — 开发补丁 427

- 修复首页 Genre 提示包装层导致的弹性布局收缩，恢复环形图正常尺寸；Tooltip 锚点提供可选的全宽弹性布局，不影响其他提示使用。列表模式 BookOpen 图标改为与表格一致的 15px 尺寸及 1.6 线宽，表格分支不变。

## 0.2.0 — 开发补丁 426

- 专辑简洁列表将其他版本入口移到时长左侧，按钮尺寸与收藏操作一致；仅调整列表模式，表格模式保持原样。首页 Genre 环图与图例共用悬停选中状态，取消扇区位移，改为轻微高亮；悬浮提示显示流派名称和播放时长，图例点击跳转保留。

## 0.2.0 — 开发补丁 425

- 专辑曲目简洁列表的时长、收藏与更多操作增加适度间距，播放图标与曲目编号居中对齐；首页流派环形图增加轻微扇区悬浮反馈，并显示流派名称和播放时长。

## 0.2.0 — 开发补丁 424

- 曲目表增加统一显示设置入口；专辑详情支持表格与简洁列表切换，专辑表格和普通曲目表分别保存现有数据列的显隐偏好。

## 0.2.0 — 开发补丁 423

- 首页布局区块卡片直接进入内部设置，固定区块统一使用禁用的显隐及排序控件并标记锁定；子项列表仅保留行间分割线。个性化面板按内容宽度排布说明及右侧操作。

## 0.2.0 — 开发补丁 422

- 首页采用统一注册的区块契约，设置改为区块总览与独立标签页。顶部统计和专辑分类固定，其余区块独立显隐及排序；隐藏区块不再发起专用查询、预取和刷新，保留子项偏好与独立详情访问。

## 0.2.0 — 开发补丁 421

- 聆听日历自然年视图使用主题色空心方格标记未来日期，保留范围外空白、既有统计、点击反馈和固定网格布局。

## 0.2.0 — 开发补丁 420

- 聆听日历统一滚动与自然年的网格尺寸和布局，收紧年份栏与热力图间距并对齐颜色图例；曲库分布精简标题及摘要，首页仅显示前六项，通过更多进入完整分类。

## 0.2.0 — 开发补丁 419

- 聆听日历默认最近365天，新增自然年选择、按范围缓存及紧凑方格；独立曲库分布新增曲库流派，三项支持显隐与排序，排行和分布使用响应式等高卡片。

## 0.2.0 — 开发补丁 418

- 整理首页 HTTP 参数解析，保持查询契约；流派环图恢复紫色圆润样式，按弧段大小自适应圆角，保留无分割线图例。

## 0.2.0 — 开发补丁 417

- 首页顶部统计选择器移除行分割线；流派环图采用细环、统一平端与窄间距，图例紧凑对齐且无分割线。

## 0.2.0 — 开发补丁 416

- 首页排行按时间范围及项目独立缓存，当前范围优先、其余后台预取，切换与排序不重复查询；聆听统计固定显示，专辑分类支持排序，设置行统一侧栏式显隐和排序，流派环图与图例响应式排版。

## 0.2.0 — 开发补丁 415

- 首页专辑标题与标签统一，恢复聆听时间范围的选中反馈。聆听排行支持五项独立显隐及排序，新增作曲家排行和流派环形图；扩展统计新增音频规格分布，日历独占整行，分布卡片共享布局和组件。

## 0.2.0 — 开发补丁 414

- 首页优先加载当前分类，批量预取其他已启用分类，全部平等缓存12张预览专辑；更多保持24张分页并独立查询。统计独立加载，聆听刷新按数据依赖限频，保留现有横向浏览、界面布局、日历及播放契约。

## 0.2.0 — 开发补丁 412

- 聆听日历满宽布局保持已确认 Demo 的几何比例：横纵间距和方格圆角均为边长的 20%，按总周数及动态间距计算方格边长，保留窄屏最小 12px 方格和内部滚动。其余视觉、数据、交互及首页设置不变。

## 0.2.0 — 开发补丁 411

- 聆听日历按确认的设计还原日期范围、统计层级、月份与星期标签、方格描边和圆角、颜色图例、主题提示浮层及日期选中反馈，保留满宽方格和窄屏滚动。修正首页通用按钮样式对日历方格的覆盖。

## 0.2.0 — 开发补丁 410

- 首页专辑区改为六个平级可选分类，默认最近添加和最近播放，至少保留一项，标题随所选分类变化。聆听日历按面板宽度铺满等比例方格，窄屏横向滚动。包含 v408 手机底栏与 v409 首页个性化的累计改动。

## 0.2.0 — 开发补丁 409

- 首页布局个性化：四个统计槽位支持九种统计，单组专辑展示增加收藏、随机发现、重温收藏、历史上的今天，保留最近活动子切换。
- 聆听排行整组显隐；新增默认关闭的主题色聆听日历和音源分布，沿用现有曲库及聆听数据。
- 外观个性化新增首页布局对话框，独立保存浏览器偏好。

## 0.2.0 — 开发补丁 408

- 个性化新增手机底部导航设置，固定音乐库和更多，可选择中间两个入口、自动交换、实时预览和独立恢复默认。保留侧栏偏好、离线布局、播放上下文及更多历史；详情高亮与底栏配置统一。

## 0.2.0 — 开发补丁 407

- 外观设置新增个性化侧栏导航，可隐藏非必需入口、调整组内顺序和恢复默认，在线桌面与手机更多菜单共享浏览器偏好。保留全部路由和插件能力、固定移动导航及 Offline 布局。

## 0.2.0 — 开发补丁 406

- 分类浏览增加发行年份、音频规格和音源。发行年份优先正式专辑发行日期，缺失时采用原始标签年份；规格组合及音源动态来自曲库。分类计数、详情和随机播放统一匹配，不增加存储。

## 0.2.0 — 开发补丁 405

- 新增标准「分类浏览」入口，默认发行类别、唱片公司、作词、演唱，支持动态 Credits 职责、contract 字段及图标配置、常用分类排序、搜索、专辑/曲目详情与分类范围内播放、随机及队列操作。实时读取正式元数据，不新增数据库表。

## 0.2.0 — 开发补丁 404

- Spectrogram 频率轴采用更细的自适应刻度和 Spek 风格整数 kHz 顶部标签，按实际字体宽度预留轴标签边距，修复裁切及相邻文字碰撞，保持精确频率映射与完整 PNG 导出。

## 0.2.0 — 开发补丁 403

- Spectrogram 采用 Spek 式 FFT 标定、时间区间对数平均与 SoX 色谱，保留全部频率 bin。后端仅生成热图，前端自适应绘制文字、坐标轴和色标，保留声道选择、原始大小及完整 PNG 导出。

## 0.2.0 — 开发补丁 402

- 新增 Spectrogram 插件：文件目录中可用 FLAC 的右键菜单显示整曲时频谱，原始采样率、独立声道、固定 dBFS 色标与 PNG 保存。按需分析，不持久化。

## 0.2.0 — 开发补丁 401

- 商品原始响应统一存放于独立 `metadata_cache.sqlite3`；正式曲库保留商品关联及已采用元数据。清理保留关联、原生标签、活动请求与缓存签名复核。
- Apple 日英原始 JSON 紧凑保存，双语事务和完整字段保持不变。历史缓存通过外部一次性迁移处理。

## 0.2.0 — 开发补丁 400

- 统一重复音源检查曲目行的音源、规格和操作按钮列；桌面同中心线，窄屏将音源、规格和操作放在同一信息区，完整保留路径与证据。

## 0.2.0 — 开发补丁 399

- 优化 Duplicate Audio Finder 的扫描控制、进度、分组证据、曲目行及窄屏布局，折叠状态即可比较各级匹配证据。
- 批量元数据补全预览列出 ISRC 冲突的专辑及数量，标记受影响的卡片，展示曲目、平台和实际冲突值；警告与写入确认共用选定字段对应的冲突集合。

## 0.2.0 — 开发补丁 398

- 新增 Duplicate Audio Finder：独立同名、ISRC、STREAMINFO MD5 及实时 PCM MD5 查重，支持全库、音乐库、专辑与目录范围，结果分组、按组解码验证、搜索与定位。单任务内存报告，曲库及音频文件只读。

## 0.2.0 — 开发补丁 397

- 修复 Track Credits Composer 跳转仅限当前曲目索引关系的问题；支持匹配已有可见作曲家页面，保留独立 Composer 索引和署名原文。

## 0.2.0 — 开发补丁 396

- 移除 Qobuz Credits 职责白名单，按署名结构与同曲独立姓名证据解析，保留新职责和原有多人、with 规则。

## 0.2.0 — 开发补丁 395

- 撤销 v394 播放期间持续 REST 降级轮询；Native 位置事件停滞或确认服务器重启时，由在线会话层关闭并重建 SSE，恢复真实位置事件。保留完整状态同步、超时取消及旧会话命令保护。

## 0.2.0 — 开发补丁 394

- 修复 Native 重启或重连后音频继续播放但前台进度及歌词停滞的问题。监测当前播放实例的有效位置更新，缺失时恢复 REST 同步；新会话或播放实例的状态同步失败后可重试，卡住的状态请求可超时取消，保留过期命令保护。

## 0.2.0 — 开发补丁 393

- Qobuz 提供独立 Credits 能力，从 performers 解析多人及多职责署名，保留原始职责与人名，识别尾部 with 修饰词。不改变来源获取顺序。

## 0.2.0 — 开发补丁 392

- 制作人员编辑区采用紧凑职责与姓名布局，编辑及移除元数据按钮统一对齐。支持空名单新建、职责新增、重命名和删除，防止重复职责覆盖已有人员。

## 0.2.0 — 开发补丁 391

- 专辑元数据编辑器的制作人员支持按曲目展开并复用姓名 Token 编辑；真实手动修改将整组 Credits 标记为自定义，保留原有字段获取、来源展示和保存流程。

## 0.2.0 — 开发补丁 390

- Track Credits 仅展示已采用的结构化 Credits；Composer 缺失时读取原始 COMPOSER 标签，不再展示四个独立创作者字段。
- mora 提供独立 Credits 能力，从四个原始创作者字段结构化提取，保留原有字段映射与自动获取规范。

## 0.2.0 — 开发补丁 389

- 修复商品关联平台 Tab 同时显示获取中与待保存的问题；提交中的平台显示保存中，失败后恢复待保存状态，保留多平台独立选择。

## 0.2.0 — 开发补丁 388

- 已关联商品主动刷新成功后允许再次保存关联；保留普通缓存读取的禁用状态、取消及提交反馈。
- 回归验证旧 Apple 商品新增 Credits 后可确认同一关联，并经原有字段采用及保存流程持久化。

## 0.2.0 — 开发补丁 387

- 恢复 Apple 专辑及曲目英文资源入口；Credits 在原有曲目资源中按双语身份解析，保留独立字段与完整原始缓存，恢复 Provider 管理缓存配置。
- 回滚自动滚动，恢复手动滚动、短名单居中、对称留白及低对比度右侧细滚动条。

## 0.2.0 — 开发补丁 383

- Track Credits 固定标题与面板，超高名单在内部缓慢往返滚动，首尾停顿并保留上下留白；短名单保持居中。

## 0.2.0 — 开发补丁 382

- Track Credits 使用统一署名列表与现有纵向滚动区域，保留封面背景和创作者链接。
- Composer 展示优先采用 Credits 明确署名，其次独立字段、最后原始标签；其他创作者字段与详细署名各自展示，保存与索引规则不变。

## 0.2.0 — 开发补丁 381

- 修复弹窗中原生禁用按钮的视觉状态，统一商品关联、字段采用和年份选择的操作状态与反馈。
- 刷新关联商品时更新缓存并使当前编辑会话的字段预览重新读取；已有相同商品关联无需重复保存。
- 关联保存及解除操作显示提交、成功和错误状态，保留失败时的待保存选择。

## 0.2.0 — 开发补丁 380

- Apple 按商品身份及语言复用原始缓存，缺少字段采用统一缺失状态。主动刷新更新完整双语快照。
- 已保存商品关联直接使用原 ID，普通缓存及其他来源不受影响。

## 0.2.0 — 开发补丁 379

- Apple 商品关联、刷新和字段获取统一使用包含 Credits 的完整日英双语商品快照；Genre 与 Credits 投影共用该资源，取消独立 Credits 下载及英文专辑摘要入口。
- Provider 负责完整商品缓存；资源处理器接收注册配置以隔离商品缓存身份。

## 0.2.0 — 开发补丁 378

- 新增独立曲目 Credits 字段及 Apple Music 双语制作人员资源能力，英文职责、日文姓名按资源身份关联，整组单来源保存。
- 保留现有创作者字段、Composer 索引与其他 Provider；标准元数据存储和展示不依赖在线插件。
- Credits 支持在线预览、采用、缓存批量补全及详情展示；未匹配、缺失或不完整资源不清空已保存值。

## 0.2.0 — 开发补丁 372

- 保留停用或移除音乐库前产生的聆听记录；统一音乐库保存后的播放生命周期和事件通知。
- 统一 Online 音乐库快照应用，拒绝过期请求结果；完整校验音乐库表约束和曲目索引。
- 明确启用音乐库查询命名，清退历史前端源码并统一 package 版本。

## 0.2.0 — 开发补丁 371

- Offline 队列按本地曲目身份持久化，Online 仅依据已确认的启用库状态清理队列。
- 音乐库可见性谓词统一管理，移除无读取用途的派生专辑表及触发器，统一 Library 命名与入口校验。
- 一次性迁移支持中断恢复并复用正式 Schema，保留历史曲目与个人记录。

## 0.2.0 — 开发补丁 370

- 音乐库目录统一由 SQLite library 单表管理，每库独立创建时间；曲目、设置、扫描、文件及插件统一 Library ID 契约，不保留旧字段兼容入口。
- 普通访问要求所属音乐库存在且启用；历史失效记录维护独立。停用或删除清理 Online 播放队列，修正元数据读取及归并预览范围。
- 支持仅保存、保存并扫描新增启用目录；停用隐藏在线内容并排除访问及扫描，保留索引及个人资料。
- 修正转码缓存及环境设置行文字对齐。

## 0.2.0 — 开发补丁 365

- Audio Visualizer 恢复原始品牌紫色柱状频谱。
- 设置按业务分区独立保存，艺术家规则分别提交；统一设置操作状态，支持分区定位及播放设置入口。

## 0.2.0 — 开发补丁 364

- Audio Visualizer 增加柱体横向受光、柔和轮廓与背景光感，保持原频谱数据和布局。

## 0.2.0 — 开发补丁 363

- Audio Visualizer 调整柱体比例、柔和渐隐与频率轴，保留原有频谱分析及幅度参考。

## 0.2.0 — 开发补丁 362

- Audio Visualizer 优化柱体圆角、频率色彩与柔和渐变，保留源音频频谱数据及显示范围。

## 0.2.0 — 开发补丁 361

- 减薄公共输入框、选择器和搜索框的内侧焦点指示，保留滚动区域防裁切修复。

## 0.2.0 — 开发补丁 360

- 修复公共输入框、选择器及搜索框的焦点边框在滚动区域被裁切的问题。

## 0.2.0 — 开发补丁 359

- 转码缓存统计与转码环境使用统一设置行，艺术家分隔符及受保护名称移入独立管理对话框。

## 0.2.0 — 开发补丁 358

- 设置页按播放、音乐库、外观、插件和账户分区，复用公共 Tab，切换保留未保存输入。
- 艺术家全局归并规则移入独立对话框，保留人物详情的别名管理入口。
- Audio Visualizer 恢复原始柱状频谱，移除 Mirror 样式及切换控件。

## 0.2.0 — 开发补丁 353

- 独立扩展页面支持 NOW PLAYING 侧栏及顶部显示开关，复用音乐库页面的显示偏好与响应式布局。

## 0.2.0 — 开发补丁 352

- Audio Visualizer 增加频谱柱顶部留白，保持画布外部尺寸与移动端布局。

## 0.2.0 — 开发补丁 351

- Audio Visualizer FFT 窗口调整为 4096 点，增强短促声音的动态响应，保留 32 频段及每秒 20 帧分析。

## 0.2.0 — 开发补丁 350

- Audio Visualizer 显示范围调整为 −80～−15 dBFS。

## 0.2.0 — 开发补丁 349

- Audio Visualizer 收窄显示动态范围至 −80～−7 dBFS，提高柱高与动态响应，动画目标提升至 60 fps，保留源频谱分析数据。

## 0.2.0 — 开发补丁 348

- Audio Visualizer 使用 Resonance 紫色渐变，保留深色频谱视觉区与响应式布局。

## 0.2.0 — 开发补丁 347

- Audio Visualizer 使用简洁的音乐频谱视觉区，按实际容器宽度调整曲目信息、频率刻度和画布高度。

## 0.2.0 — 开发补丁 346

- 新增 Audio Visualizer 独立扩展页，使用源文件频谱分析与当前播放进度同步，支持在线 Browser 和 Native。

## 0.2.0 — 开发补丁 345

- Signal Path 独立管理手动测量、节点生成和传输详情；播放控制只提供只读事实，PlayBar 使用普通 Native 状态显示采样率和 Exclusive。
- 全局播放 Toast 与页面路由解耦；移除无消费者的常驻状态和旧诊断编码名单，保留真实设备及协商保护。
- Original 直接复用曲库音频规格，不再额外准备资源描述；仅在媒体加载失败时检查原始资源是否可用，忽略过期结果。

## 0.2.0 — 开发补丁 344

- 恢复 Native Signal Path 蓝牙输出及已知上游转换的橙色警示，不恢复全局保真认证。
- PlayBar 播放模式、歌词和队列图标间距缩小 15%，图标及点击区域大小不变。精简独占设置说明。

## 0.2.0 — 开发补丁 343

- 移除 CoreAudio 设备音量控制功能，保留播放器软件音量及其每设备偏好。
- PlayBar 将 Exclusive 合入音频规格标签，沿用原有配色；统一播放模式、歌词和队列图标尺寸，输出浮层增加独占模式开关。
- mpv 独占声道兼容修正设为默认启用的可选设置；关闭时使用 mpv 原生协商，保留设备保护。

## 0.2.0 — 开发补丁 342

- 播放模式使用 Globe / Server 图标，PlayBar 仅显示图标，位于歌词入口左侧。
- 上一首边界、不可用曲目、空队列添加、准备期间的进度调整及失效队列操作提供反馈。

## 0.2.0 — 开发补丁 341

- 输出菜单改为 PlayBar 锚定式浮层，紧邻音频链路，复用紧凑音质选择器样式。
- Signal Path 悬浮提示优先在侧方展开，支持移入与选择文本。
- 选定输出设备后即可独立保存设备音量，优先使用 CoreAudio 虚拟主音量，保存后读回实际值。

## 0.2.0 — 开发补丁 340

- Signal Path 详情改用共享悬浮提示；手动下一首在队列末尾使用短时提醒，不中断当前播放。
- 在线元数据选择复用固定弹窗 footer；选择 Native 草稿时立即隐藏淡入淡出设置。
- PlayBar 增加快速播放模式与 Native 输出设备选择，保留音频规格入口，Exclusive 使用绿色。
- 在 Native 设备设置及输出选择增加按需 CoreAudio 设备音量管理，独立于软件音量、播放命令及 Signal Path 观测。

## 0.2.0 — 开发补丁 339

- 修复 Native Signal Path 虚拟流部分字段缺失时的格式变化漏报，区分设备状态未知、未确认绑定及明确断开。
- 拒绝无效或过期诊断快照，部分观测独立显示，失败时完整标记同实例陈旧链路。
- Web 手动采样率测量单一在途，丢弃被恢复播放或资源变化中断的测量，提供局部失败反馈；不增加自动探测或缓存。

## 0.2.0 — 开发补丁 338

- 收束 Signal Path 为格式观察：保留绿色节点图标，按播放器与系统阶段显示采样率、声道数及精度变化，移除全局 Bit-perfect 认证。
- Native 页面可见时单请求连续观测，完成后等待一秒；Browser 保留原有事件机制，首选采样率仅暂停时手动测量，离页清除；不新增诊断缓存或后台任务。
- FFprobe 动态能力查询保留既有缓存，避免冷查询期间占用共享锁；不修改正常播放与输出协商策略。

## 0.2.0 — 开发补丁 337

- 删除 FLAC 编码分类特例及转码结果的静态分类，统一由 FFprobe 能力表判断；缺失证据保持未知。
- Native Signal Path 在页面可见时按播放实例更新快照，恢复播放不再丢失链路；普通状态 revision 不再使快照失效。

## 0.2.0 — 开发补丁 336

- Signal Path 后端诊断按页面单次快照触发，独立 IPC 读取详细 Native 规格；常规播放仅保留设备状态及协商保护所需事实。
- 恢复 FFprobe 动态编码能力分类与共享查询缓存，移除展示用有损名单；未知编码不认证。
- Browser 首选采样率于首次起播前读取，沿用会话缓存与设备失效机制，切换页面不创建 AudioContext。

## 0.2.0 — 开发补丁 335

- Signal Path 只消费已有播放状态及媒体规格，诊断与播放、Original、转码和扫描解耦；保持 Native 实际输出协商与独占保护。
- Browser 保留设备首选采样率，在打开诊断或主动刷新时异步读取，不阻塞播放。
- 集中少量公开 PCM 样本表示及编码事实，展示不再查询 FFprobe 能力表；未知不认证，真正转码仍独立使用实际音源规格。

## 0.2.0 — 开发补丁 334

- 已确认 FLAC 编码的无损性质不依赖辅助能力查询，保留实际 FLAC 转码档位。
- Native 输出协商验收区分匹配、不匹配和证据不足，已知异常优先阻止输出，未知不认证为 Bit-perfect。
- FFprobe 能力查询失败短暂冷却后按需重试，缓存原始音轨规格，避免临时未知诊断固化在文件探测缓存中。

## 0.2.0 — 开发补丁 333

- 使用现有 FFprobe 能力查询替代额外 FFmpeg/WavPack 共享库装载，统一编码事实、样本格式与标准声道标识。
- 混合编码模式未知时不伪造无损结论，保留原始播放；保持 Native 输出格式协商及原有 FLAC/AAC 转码路径。
- 修正歌词 API 回归测试的扩展 ID。

## 0.2.0 — 开发补丁 331

- Native 独占针对同一输出流的冲突声道格式进行能力协商，验证实际输出后解除静音，避免立体声音乐误入低质量单声道路径。
- 统一实际 Codec ID、FFmpeg Codec Descriptor、WavPack 实际模式、PCM 容器位宽与有效精度及标准声道布局；未知证据不冒充无损，移除手工编码名单。
- 读取 CoreAudio Virtual / Physical Format 和首选布局，前端消费结构化规格；保留原 Signal Path 布局及播放生命周期。

## 0.2.0 — 开发补丁 330

- Bit-perfect 先判定已知损失，再检查透明输出的必要证据；保留共享模式的未知状态，统一音源编码分类。
- 明确公共播放生命周期和模式切换结果，目标就绪后再执行原模式退出；Native 设置的探测、保存校验与切换策略由 Controller 协调。
- 公共播放状态使用深只读视图，音质及淡入淡出改为可选能力，Signal Path 消费诊断展示摘要而非 Browser Resource；队列操作成功提示等待命令结果。

## 0.2.0 — 开发补丁 329

- Native 命令直接委托 Controller 持有的连接，消除 Store 重复查找及未初始化命令静默丢弃。
- 以共享 SSE 实际连接状态启动/停止断线降级轮询，空闲及暂停不触发周期请求；重连和服务端 Epoch 变化重新同步，丢弃过期响应。

## 0.2.0 — 开发补丁 328

- 公共 Player 改为显式 Controller 契约，播放界面使用能力、诊断和交互策略，不依赖各模式私有 Store；保留 Browser 执行策略。
- Native Controller 独立管理 REST、SSE、轮询及命令生命周期，拒绝过期响应和跨服务端重启的命令；歌词跟随当前曲目变化。
- Native 队列抽离为独立领域模块，保留随机游标及会话恢复，增加 Browser / Native 共享行为测试。

## 0.2.0 — 开发补丁 327

- Browser / Native Signal Path 统一音频规格和有损源标记；Native 仅展示实际处理节点，保留原面板布局及输出刷新入口。

## 0.2.0 — 开发补丁 326

- Native 播放设置恢复公共 SettingField 行布局，保留 mpv 自动检测保存与设备状态；Signal Path 图标颜色按已知处理事实及 Bit-perfect 结果显示，保留原面板和样式。

## 0.2.0 — 开发补丁 325

- Native Signal Path 恢复原有单列布局及样式，保留专属图标及音频规格文字，独占与 Bit-perfect 状态回到原输出节点。

## 0.2.0 — 开发补丁 324

- Native 播放设置改为紧凑的独立配置区；保存时自动检测 mpv 路径，可独立保存路径，设备失效时保留原设置并提示重新选择。
- Native Signal Path 使用专属图标、解码及输出规格、独立硬件摘要；播放条避免重复 Native 标签，显示已确认的采样率和独占/Bit-perfect 状态。

## 0.2.0 — 开发补丁 323

- Native 播放设置增加服务端 mpv 路径，默认从 PATH 查找；支持手动修改、刷新设备、保存路径和重启恢复。设备探测和播放使用同一路径，无效路径不影响当前播放。
- 合并未应用的 v322 Native Playback，保留 Browser / Offline 执行层。

## 0.2.0 — 开发补丁 322

- 新增 macOS Native Playback：独立服务端队列、mpv 私有 IPC、CoreAudio 设备及独占诊断、独立设置与暂停会话恢复。
- 设置页选择 Browser / Native；PlayBar 不增加模式入口，Native 替换转码音质信息。Browser 与 Offline 的播放执行、资源、音量和存储保持独立。
- Native Signal Path 按实际设备及增益判定 Bit-perfect；不自动选择默认设备或提高音量。
- 本轮以 v319 为实现基线，不包含作废的 v320 SQLAlchemy 方案。

## 0.2.0 — 开发补丁 319

- 完成浏览器执行与音源的职责边界，聆听统计接收实际播放采样，完整播放缓存订阅缓冲状态；保留原资源租约、预取、会话及离线行为。

## 0.2.0 — 开发补丁 318

- 抽取 Browser Playback Strategy，统一浏览器媒体执行、事件、资源生命周期、淡化与输出诊断；保留 Player Store 的队列、会话及 UI 行为。

## 0.1.0 — 开发补丁 317

- 修复 Qobuz Downloader 文件大小格式化的失效导入，下载进度、速度及文件大小统一复用公共格式化方法。

## 0.1.0 — 开发补丁 316

- 批量元数据补全搜索与来源筛选统一字号，保留手机端单行页签横向滚动和隐藏滚动条。

## 0.1.0 — 开发补丁 315

- 批量补全手机端页签单行横向滚动，搜索和来源筛选紧凑等高，缓存卡片分隔线对齐；未关联缓存位于检查项之前。
- 曲目信息基础元数据专辑值复用专辑链接，收藏按钮移至更多菜单左侧。

## 0.1.0 — 开发补丁 314

- 仅可解除的已保存商品关联展示缓存商品名称、艺人及当前采用的专辑字段，保留手动解除。
- 未关联缓存列表统一为商品汇总行，移除折叠及内部范围明细；搜索、来源筛选和选择操作集中于页签下方的紧凑工具栏，选中统计仅在底部操作区显示。

## 0.1.0 — 开发补丁 313

- 未关联缓存来源筛选移至选择操作栏，隐藏无信息的单份缓存展开入口。
- 缺失来源和无法读取的未关联缓存允许确认清理，实际关联及活动任务保护不变。

## 0.1.0 — 开发补丁 312

- 批量元数据补全新增未关联缓存页签，按商品汇总各连接范围和语言的缓存，支持搜索、筛选、跨页选择及确认清理。
- 清理前重新核验关联、原商品证据、活动下载及缓存内容，保留无法核验的记录。

## 0.1.0 — 开发补丁 311

- 曲目维护恢复原一键清除、移除所选入口。全局清理在原确认流程中同时预览无曲目专辑资料，与曲目清理在同一事务执行；单独选择曲目不影响其他资料。
- 人物确认预览默认显示部分名单及剩余数量，可展开完整名单；曲目与人物确认弹窗的操作区保持可见。
- 缓存页采用紧凑布局，按屏幕宽度调整类别卡片，显示实际文件数量及适合的大小单位。

## 0.1.0 — 开发补丁 310

- 音乐库维护集中管理失效曲目、孤立人物及无引用媒体缓存。曲目页保留原有操作，提供无曲目专辑资料的汇总清理。
- 跨专辑合并最后一首旧曲目时选择合并或移除旧专辑资料及收藏，取消保留孤立资料的处理方式；标准删除预览和个人数据筛选只涉及标准资料。
- 人物清理保护演唱、主创、作曲及别名关系，确认后移除孤立身份及个人资料；删除后的身份 ID 不再复用。
- 按类别回收无引用的人物图片、封面及波形文件，保留仍有曲目或人物引用的文件。

## 0.1.0 — 开发补丁 309

- 曲目更多菜单及其他版本菜单根据触发位置和视口剩余空间限制高度，菜单内部可滚动，保留全部操作。
- 产品副标题统一为 Personal Music Library。
- 前后端测试按功能领域归类，合并同类检查，移除纯文案、固定样式及过时实现断言；保留业务、数据安全、事务、接口与交互回归，并修复 FLAC 格式测试导入路径。

## 0.1.0 — 开发补丁 308

- 提取公共专辑文字链接、分页、搜索框、单选按钮组和原生任务进度条，沿用各业务页面的布局、尺寸、文案及操作规则。
- 歌词跟随与收藏的共享选中背景不透明度调整为 65%。

## 0.1.0 — 开发补丁 307

- 专辑卡片播放入口与详情链接独立；读取整张专辑时显示等待状态并防止重复操作。
- 歌单写入成功与列表刷新失败分别反馈；歌单首次加载、重试及同歌单刷新状态更清晰。
- 修正连续错误提示计时、下载列表刷新状态以及歌词偏移待保存期间的读取顺序。
- 曲目表格在原专辑文字和更多菜单提供关联跳转；移动端歌词工具栏外置跟随；空队列禁用清空按钮，非空直接清空。

## 0.1.0 — 开发补丁 306

- 统一歌词跟随与收藏按钮的选中背景、普通边框和封面背景下的视觉反馈，收藏保留实心图标。
- 优化播放与缓存设置、来源设置与字段反馈、FLAC 检查及通用请求错误的用户文案。
- 整理 README 的长期功能说明、设计边界和公开契约。

## 0.1.0 — 开发补丁 305

- 提高歌词跟随按钮选中状态的背景不透明度，并加强边框辨识度。

## 0.1.0 — 开发补丁 304

- 移动端更多恢复页面声明的独立滚动面板；播放详情页不干涉歌词自动跟随。
- 应用顶栏返回与前进跳过同一路由的较早重复访问，保留浏览器原生历史。
- 首页专辑时长排行隐藏规格；曲目表格将添加歌单操作留在更多菜单中。曲目信息保留紧凑规格、专辑链接及专辑和艺术家跳转；歌词工具栏外置收藏，调整跟随选中样式。
- 调整 FLAC 编辑、音频完整性及 mora 标签检查的操作菜单文案。

## 0.1.0 — 开发补丁 303

- 播放资源的准备、过期请求释放、挂载和缓存替换由 `resource-lifecycle.js` 管理，继续由同一个 Player Store 协调音频、队列、聆听及持久化。
- Qobuz Downloader 在插件管理增加连接设置入口，复用下载页面的既有连接弹窗和插件 Dispatch；不新增凭据存储或核心专用入口。
- 移动端更多记住上次子页面及主内容区滚动位置；从其他标签返回时恢复上次访问，再点击更多返回菜单并恢复菜单位置。在线与离线分别保存，不可用的插件页面回退至菜单。

## 0.1.0 — 开发补丁 302

- 大播放页波形高度调整为 60px，底部播放器波形保持 28px。
- 播放队列的状态、顺序、增删移动、随机循环及恢复规则由独立队列模块维护；滚动随机的请求参数、补充去重及历史裁剪独立。Player Store 协调资源、媒体事件、随机请求时序与持久化，复用现有排序和保存契约。

## 0.1.0 — 开发补丁 301

- 侧栏版本从前端 package manifest 读取，产品版本固定为 0.1.0，补丁编号仅用于开发交付；清理样式注释中的历史细版本前缀。
- 右侧播放队列及歌词空态使用剩余空间垂直居中，保留信号卡、队列摘要和短窗口滚动；不改变封面布局。
- 艺术家 Release Type 分组偏好保存在当前浏览器，继续使用原有分组资格、排序及分类规则，不支持的页面不显示分组且不清除偏好。
- 大播放页波形高度降低 10%，底栏高度、柱形路径和进度交互保持不变。
- Now Playing 展示面板与浏览器 Media Session、音频设备及缓冲状态读取职责独立，保留原播放器控制及资源生命周期。

## v0.1.300

- 歌单页面的请求、筛选、批量选择、排序及修改流程迁入页面状态模块；设置的配置保存与归并确认、管理员密码流程分别维护。
- 专辑元数据编辑中的曲目草稿、标签采纳和扩展编辑校验独立维护，仍由编辑会话控制请求取消、暂存及保存。
- Playback 拆出队列、Track Credits、Track Info、Signal Path 四个渲染面板，保留原播放状态、歌词滚动引用、资源请求和生命周期；补齐队列上下移动图标的原有缺失 import。
- 新增六项页面及面板边界回归测试，保留原模板和样式规则，不改后端或数据库。

## v0.1.299

- 将时间、专辑时长和音质显示格式从 HTTP 客户端迁入公共格式模块，更新标准页面及扩展的真实引用。
- 拆分曲库查询及操作、目录浏览搜索与菜单布局、艺术家别名状态与弹窗、首页请求与轮播，以及全局搜索页状态；目录文件行独立为组件。保留路由、数据、缓存、现有交互与样式契约。
- 增加过期请求、目录生命周期和尺寸、别名身份切换、轮播清理及组件绑定回归测试。

## v0.1.298

- 拆分 App Shell 的登录表单、桌面与移动导航、顶栏及播放侧栏；搜索交互和侧栏状态独立为应用生命周期内的状态模块。
- 保留认证、共享歌词会话、艺术家署名查询、扩展宿主、路由、布局和样式规则；迁移相关回归测试并增加状态生命周期检查。

## v0.1.297

- 将前端源码按 app、core、shared、features 和 extensions 组织，入口保留 main.js，标准路由声明移至 app/router.js；迁移页面、组件、Store、辅助函数、主题与引用路径。
- 增加目录、相对 import、公共层依赖及标准功能禁止静态依赖具体插件的架构约束；同步已有测试路径、路由模拟器与源码导出工具的项目根目录识别。保留离线构建入口、插件发现、CSS 加载顺序、现有业务和播放行为，不引入兼容转发入口或新依赖。

## v0.1.296

- 延长可选播放淡入淡出：播放/恢复 300 ms、暂停 250 ms、手动切歌淡出 400 ms 及淡入 350 ms。保留默认关闭、单音源及取消机制。

## v0.1.295

- 播放详情的资源错误提示独立于背景与歌词面板，增加重试入口，区分读取失败与无歌词；不修改扫描或清理策略。
- 新会话达到 15 秒实际聆听才持久化；保留 30 秒普通曲目计数门槛，短曲计数至少需达到新门槛。共享聆听策略集中到 `contracts/listening.json`，旧记录不自动删除。
- 设置增加默认关闭的播放淡入淡出，使用单 Audio 临时音量增益，取消过期过渡；保留自然结束、Seek、音质切换及模式退出行为。

## v0.1.294

- 将 Album Organizer 和 Online Metadata Manager 的四项专用查询迁回所属扩展 Repository，保留 SQL 及事务语义。
- 修正核心 SQL 架构守卫对普通业务 execute 的误判，增加核心禁止依赖可选扩展的检查及物理移除扩展后的标准 HTTP 回归测试。
- 不修改播放统计、播放链路、扫描策略、前端、数据库 Schema 或依赖。

## v0.1.293

- 曲库设置、扫描、转码与波形服务显式注入依赖，收窄九个 Controller 的依赖边界。
- 曲目、专辑、艺术家、失效曲目及搜索条件的 SQL 归入持久化层，业务查询传递领域筛选参数；艺术家 Schema 初始化归入 Schema 模块。
- 增加架构约束及筛选契约测试，保持 SQLite、现有事务、公开 API 和前端，不引入 SQLAlchemy。

## v0.1.292

- 首页、搜索、曲库统计和来源等跨域读模型分离业务投影及 SQL；流派、作曲家派生索引按刷新规则、Repository、Schema 组织。
- 认证、Provider 元数据缓存、集合导入与个人引用、扩展元数据查询的数据访问归入对应 Repository，保留现有连接策略、事务、触发器和查询排序。
- 不修改 SQLite Schema、公开 API、前端或依赖；增加派生索引、缓存回滚与数据访问边界测试。

## v0.1.291

- 曲目扫描、失效维护、文件夹查询、文件迁移与根目录设置的 SQL 归入曲目 Repository；艺术家成员、别名归并、置顶及头像展示持久化归入艺术家 Repository。
- 专辑和曲目元数据、歌词偏移分离持久化操作及 Schema；索引、维护、文件夹和艺术家服务显式注入依赖。保留现有事务、触发器、API 和前端。
- 保持 sqlite3；SQLAlchemy 引入需用户单独确认。

## v0.1.290

- 收藏和聆听记录分离 Service、Repository 与 Schema，保留重复记录校验、实际聆听区间统计、跨集合状态及原子引用迁移。
- 曲目、专辑、艺术家读服务按领域归位，抽离主要读写 SQL、表定义和艺术家规则；曲目索引及失效维护归入曲目领域，搜索、流派与统计保留跨域读模型。
- 保留集中 Controller、SQLite 事务策略、真实 Schema、公开 API 和前端行为，不引入 SQLAlchemy。

## v0.1.289

- 歌单领域分离 Service、Repository 和 Schema，Controller 显式接收歌单服务，跨集合导入回归集合交换业务。歌单引用转移及导出复用领域持久化操作。
- 继续使用共享 SQLite 事务和曲库操作锁；保持公开 API、歌单顺序、重复检测、数据表和前端行为。

## v0.1.288

- HTTP Controller 集中至 `backend/api/`，按业务拆分 Blueprint，统一请求解析与响应处理的归属。应用入口显式组装并注册；可选音频诊断保持不默认启用。
- 业务服务、SQLite 事务及 Schema、公开 API 请求响应和前端保持不变。

## v0.1.287

- 曲库服务按配置、扫描、索引写入、查询、失效维护和目录浏览分工，歌单操作及集合导入归属集合业务，应用及曲库入口负责组装服务。相关调用统一到明确的领域入口。
- SQLite 连接与事务管理集中到公共数据库模块，保留曲库操作锁、扫描事件、原有 SQL 和 Schema；不新增数据库框架依赖，不改公开 API 或前端。

## v0.1.286

- 后端按职责分域组织；HTTP 路由由认证、曲库、艺术家、元数据、媒体、集合、扩展及 Web 各自的 Blueprint 管理，应用入口仅组装服务并注册全局处理。
- 将曲目身份、文本键、原子 JSON 持久化、根目录安全路径检查、媒体扩展名及集合异常归入明确的职责模块，统一内部引用及测试路径。公开 URL、请求/响应语义、数据库结构和前端保持不变；可选本机音频诊断不默认启用。

## v0.1.285

- 恢复桌面底部播放器原有布局宽度，保留细振幅柱及按显示宽度自适应采样；完整播放页面保持原样。

## v0.1.284

- 桌面底部波形按实际显示宽度调整柱数并限制单柱粗细，宽屏优先分配时间轴空间；完整播放页面、普通进度条和移动迷你播放器保持原样。

## v0.1.283

- 波形进度条改用相对 RMS 振幅及能量聚合，保留曲目强弱变化，细圆角柱和更高的完整播放页波形；自动重新生成旧峰值缓存，播放控制及默认样式不变。

## v0.1.282

- 外观设置新增普通 / 波形播放进度条样式，默认普通。共享 SeekBar 按需获取原始音源峰值包络，主题色区分已播放区域，保留原有定位操作；加载或分析不可用时使用普通样式。
- 服务端独立波形缓存按音源指纹失效，复用 FFmpeg/FFprobe，限制并发分析，不改变播放器输出、转码和离线下载路径。

## v0.1.281

- 在线商品 Search / Fetch 统一使用 120 秒前端等待上限，超时提示同步更新，保留平台独立请求、取消及重试行为。

## v0.1.280

- mora 原商品诊断优先使用原生身份配对，对不同 materialNo 的曲目按双向唯一曲名及时长辅助配对，显示双方实际编号并比较音频规格；无法配对时单独显示曲目未匹配。
- 批量元数据补全使用公共下拉 Tab 切换检查视图；原商品差异按商品身份、音频规格和曲目未匹配分组，保留处理进度、搜索、多选和写入规则。

## v0.1.279

- mora 原商品差异沿用 Exact Match 的 materialNo 身份依据，避免发行编号变化误报；在可信完整的商品曲目表中缺少本地唯一 materialNo 时报告身份差异。保留逐曲音频规格检查、批量处理筛选及补全写入规则。

## v0.1.278

- 批量元数据补全主筛选改为可补全、未处理、已处理、全部专辑；复用可用缓存和已保存的非空目标字段判断处理进度，保留缺失明细及独立检查。
- 缓存读取和 ISRC 比较失败独立报告，补全计划、签名及写入规则保持不变。

## v0.1.277

- 修正 mora 原商品规格诊断：零值不是音频证据，不混用不同交付格式的商品和曲目规格。
- 批补全局报告原商品检查失败；缓存、ISRC 与原商品错误可一键恢复无筛选的专辑列表，不改变选择或补全规则。

## v0.1.276

- 插件注册 ID 固定为统一前后端目录的 snake_case；声明仅保留 id/name/order，统一后端 service.py:create 与前端 index.js，移除可变 ID 映射。
- 九个默认显示名称统一英文；Online Metadata Manager 与 FLAC Manager 区分职责，歌词名称明确 NetEase 来源。
- 批补主筛选改为可补全、未补全、已补全、全部专辑，按实际字段缺失判定完整性；独立收纳 Partial、ISRC 不一致与原商品差异，保留原写入规则。
- mora/Qobuz 原商品缓存检查报告可确认的同源商品身份及音频规格差异，检查错误独立报告。

## v0.1.275

- 插件声明统一提供注册 ID、显示名称和入口；前后端使用同一身份，稳定入口保存原启停选择，修改注册 ID 不改变功能挂载或已有数据目录。

## v0.1.274

- 声明式 JSON 商品搜索和详情接入公共商品、录音及音质匹配，搜索复用已有详情缓存。
- 插件入口按实际声明发现；Catalog 契约及 Provider 连接设置归所属扩展，移除具体平台的消费者特判及废弃缓存模块。
- FLAC 公共读取保留完整 Block 结构，编辑限制由编辑入口执行，完整性检查保留异常判断。

## v0.1.273

- Qobuz 在线商品输入校验归所属 Provider，本地音源识别继续提取原始标签身份。
- 批补存在缓存读取或 ISRC 比较故障时不列入已补全；Tag 完成证据须由当前原始标签佐证，原有已保存值及来源保持不变。

## v0.1.272

- Python 商品 Handler 使用原有调用契约，通过单次调用范围共享商品事实；可识别的注册签名错误按配置错误报告，实际响应格式错误保持原分类。
- 批补已补全筛选识别当前来源规范中的已保存非空 Tag 结果，保留原有待补全、在线缓存和 ISRC 诊断判断。

## v0.1.271

- 本地曲库与 Organizer 统一原生身份集合及索引标签分组，保留已有音源证据名称、映射与匹配规则。
- 标签作为支持字段的可选获取来源，复用原有原始标签提取，支持单字段、获取本页及批补；默认来源顺序、原有缺失判定及 ISRC 写入保护不变。Tag 无商品关联及在线缓存，缺少标签不生成清空覆盖。

## v0.1.270

- 商品候选原生响应、配置匹配、单字段及批量获取和 ISRC 比较共享单次操作内的解析事实；搜索的部分响应与完整缓存证据分别处理，保留用户解码映射、字段规则、原始响应及现有匹配语义。

## v0.1.269

- 批量补全的专辑、曲目字段获取与 ISRC 诊断共享单次操作中的商品解析事实；交互式批量获取复用曲目事实进行原始标签冲突确认，保留独立的字段及写入规则。

## v0.1.267

- 同一次批量字段获取复用商品响应解码与曲目事实，附加资源和字段校验独立处理。商品级匹配直接使用公共事实与有效录音证据，保留独立的字段采纳规则。

## v0.1.266

- 批量补全按来源隔离 ISRC 比较失败，保留缓存状态与其他来源的诊断和补全；无法完成比较的来源暂不参与写入，保留原有 ISRC 冲突确认。
- 配置不可用的已保存关联按实际来源获取规范区分：明确引用的来源保留错误列，其余关联单独显示，避免补充来源误入自动补全。

## v0.1.265

- 删除 Handler 的内部模块依赖清单及整个 Provider 预检查；按实际能力调用加载实现，纯身份和发行类型解析独立于在线客户端。
- 无效或缺失配置时保留批补中的已保存关联和错误原因，不使用过期配置执行请求。区分缓存缺失、缺少完整分页响应与实际缓存读取/解析失败。
- 在线日期字段接受合法的非午夜日期时间，保留平台原始字段映射、响应及外置元数据保存校验。

## v0.1.264

- 内置及自定义 JSON Provider 共用商品详情投影；Apple、Qobuz 搜索与详情复用原生商品事实，保留声明曲数、实际曲目列表、商品身份与原始响应的各自语义。
- 商品搜索与详情共用商品信息展示组件，保留现有音频规格、匹配标记、编号、UPC、首曲 ISRC 及原操作入口。

## v0.1.263

- 内置商品预览使用平台原生字段映射，取消对出厂 Provider 预设的运行时依赖；保留用户匹配配置和正常商品输出。
- 隔离无效 Provider 配置、重复 ID 及缺失实现；配置或实现错误在批量补全中显示为读取失败，并保留已关联平台，其他可用来源继续处理。
- 本地音源适配器声明原生身份，公共专辑上下文负责汇总；数据库查询使用显式列投影，Organizer 保留自身业务策略。

## v0.1.260

- mora、Apple、Qobuz 共用原生曲目身份一对一配对、完整原生证据判定及搜索候选消歧；保留各平台原有规格、ISRC、摘要证据及 UPC 规则。
- Apple / Qobuz 的不完整搜索响应统一按需读取缓存证据；商品级匹配与曲目字段提取分别维护，共用时长比较及曲目证据。旧商品匹配入口已迁移。

## v0.1.259

- 在线商品预览及曲目匹配共用曲名、原生曲目 ID、碟轨位置、时长和录音身份的字段映射；内置预览继续使用平台原生字段，自定义匹配与可写元数据映射保持独立。
- mora 与通用商品匹配共用音频规格数值比较，保留各自必需证据和数值规则；Qobuz 匹配复用同一次响应解码结果。
- 保留现有响应、缓存、来源与前端交互契约。

## v0.1.258

- 标准曲库与 Organizer 共用音频字段读取、原始标签分组及本地商品上下文构建；保留各自的来源、艺人回退和原生标签选择规则。
- 曲目匹配与 mora 身份解析复用原始标签提取，保留既有 ISRC 与匹配行为。

## v0.1.257

- 本地 mora 曲目身份及 Qobuz 商品标签解析统一归本地音源模块；在线来源复用原有身份校验，保留匹配与来源规则。
- 在线 Provider Handler、Qobuz 连接设置按需加载；Organizer 本地扫描和预览独立于在线商品服务初始化。

## v0.1.256

- 公共商品面板由调用方提供请求方法，解除对 Metadata Manager 和 Organizer 的直接请求依赖；保持原有搜索、匹配、字段采纳和保存行为。独立基于 v0.1.247，不包含 v0.1.248—v0.1.255 的待评估补丁。

## v0.1.247

- 移除 Metadata Manager 批量审计功能及专用界面、Action、后端模块和测试。

## v0.1.246

- Composer 和 ISRC 标签推荐值在本次编辑中查看后随最终保存统一采纳，切换字段或页签保留待采纳状态；显式编辑、移除和清空优先。

## v0.1.245

- 平台商品关联窗口固定底部操作栏，长搜索结果在内容区滚动。

## v0.1.244

- Qobuz 商品搜索采用综合目录、曲目所属商品及艺人发行目录，支持分页和商品 ID 去重；保留原有商品匹配和预览规则。

## v0.1.243

- 统一音乐库隐藏路径过滤，目录移动与重命名排除 AppleDouble、.DS_Store 和其他点号开头的路径；遗留隐藏索引不阻止移动，原地保留隐藏项及其所在目录。
- 清理已确认的界面冗余文案，精简操作提示，保留 SEEKTABLE 预览提示及实际风险、操作语义。
- 重写 README 和 macOS 开发指南，按现行功能、安装、数据、扩展及接口组织长期规范。

## v0.1.242

- 平台商品关联恢复至专辑／曲目页签同行、获取本页左侧，复用现有轻量操作按钮样式，保留公共 UiTabs 及操作范围。

## v0.1.241

- 专辑元数据编辑将平台商品关联置于标题栏，页签同行展示获取本页、清空本页，曲目字段单独获取；专辑编辑与 Metadata Manager 设置复用公共 UiTabs，保留原有操作范围、草稿和键盘切换。

## v0.1.240

- 文件目录移除只读提示及其占用空间；共用商品预览支持复制完整原始响应；专辑元数据编辑采用下划线页签及键盘切换，原有获取与清空范围保持不变。

## v0.1.239

- 平台商品关联的一键搜索移至对话框关闭按钮左侧，使用同尺寸图标按钮；三个关键词快捷输入使用轻量小按钮，搜索及关联行为不变。

## v0.1.238

- 标准专辑查询和保存不再传递商品关联快照，在线草稿与关联并发检查由 Metadata Manager 会话管理，保留原子提交。
- 失效曲目合并不读取商品关联冲突或提供关联管理入口；保留目标已有标识，不迁入旧关联，实际字段及个人数据继续按原规则合并。完整文件移动行为不变。
- 在线缓存的建表和读写归共享扩展模块，沿用现有数据库与表；标准来源显示通过现有可选 Action 获取名称，不再构建依赖 Catalog 预设。
- 在线获取结果解释、缺失统计及来源选项归插件，标准编辑器保留通用草稿、反馈展示及提交能力。

## v0.1.237

- 商品关联与已采用字段独立：同一草稿可采用同平台不同商品的字段，显式关联或解除关联保留草稿；保存只核对实际修改的平台。
- 失效曲目合并与文件迁移保留已有元数据及来源，专辑合并仅处理实际字段及商品关联冲突；完整移动保留目标的冲突关联。
- Apple 固定 JP，支持部分曲目响应，缺失曲目无候选值；唯一强身份匹配不再受 3 秒容差限制，弱匹配继续使用容差；来源规范允许空列表。

## v0.1.236

- 恢复商品绑定、更换及在线元数据保存，保留已有字段与来源，不要求先清除或改为自定义；保留事务、并发快照及跨专辑合并保护。

## v0.1.235

- 删除重复的标准商品关联对话框及专用路由，在线关联、链接解析和草稿提交统一由 Metadata Manager 通过现有 Dispatch 管理；保留标准数据事务、来源证据及并发快照保护。
- 失效曲目合并复用原商品关联窗口；插件停用后不显示入口，无法查询的已有来源仅支持明确解除。

## v0.1.234

- 阻止商品关联首次绑定或替换时为旧来源字段赋予新商品证据；标准编辑器解除关联与元数据草稿原子提交，核对商品标识快照，并保留同一草稿内已采用字段的商品证据。
- 专辑介绍直接使用轻量来源描述信息，无需调用在线插件设置。
- 全局插件配置异常时保留原文件、停用可选插件并报告错误；前端独立加载插件声明并隔离加载失败。

## v0.1.233

- 隔离单个插件导入和初始化故障，保留正常插件及标准服务；插件管理显示错误、重试和停用入口。
- 标准元数据编辑及失效曲目合并提供独立的已保存商品关联管理；明确解除关联仅移除商品证据，保留元数据及来源名称，旧标识变更时拒绝提交。两侧均无关联时保留无商品证据的字段，其他关联冲突保护不变。
- 临时歌词覆盖迁至共享歌词会话；切歌、移除当前曲目、重置及来源扩展停用时清理；Player Store 不含歌词状态。
- 两个扩展专用挂载点移回所属扩展；专辑介绍和编辑器统一使用来源描述符及保存的来源 ID。

## v0.1.232

- 批量审计恢复专辑展开及逐项证据布局，保留统一顶部控件，精简文案并统一间距和对齐。

## v0.1.231

- 批量审计使用统一 UiSelect / UiCheckbox，桌面专辑列表与平台证据明细采用固定列宽表格，窄屏采用响应式卡片；保留范围、筛选、全部明细及停止操作。

## v0.1.230

- Metadata Manager 在预览补全旁提供只读批量审计，默认已选专辑，可独立审计全库；比较逐曲音质、原始 UPC/ISRC、曲目数量与对应关系及专辑发行日期，不比较曲目日期。
- 区分一致、差异、部分覆盖、证据不足和不适用；支持筛选与展开各平台证据，不修改缓存、关联、来源规范或音频标签。

## v0.1.229

- Apple Music JP、Qobuz 搜索分阶段判断 Best Guess，摘要匹配无需额外详情请求，已有完整缓存和部分曲目冲突优先于摘要推测；Exact Match 保持完整原生身份验证。
- 完整预览更新对应搜索卡片已有匹配标记，保留独立页签及用户手动关联。

## v0.1.228

- Apple Music JP 与 Qobuz 商品预览显示已有音质、UPC 与首曲 ISRC；搜索仅消费原响应已有字段，不增加详情请求。复用公共原始标签 ISRC、曲目位置和平台身份匹配，Qobuz 使用逐曲规格，标题同行保留绿色 Exact Match / 灰色 Best Guess。
- Qobuz 平台关联页签复用已验证的 Comment / ALBUMID 商品身份直接获取预览；已保存和待提交关联优先，保留手动搜索及明确保存关联。

## v0.1.227

- mora 精确匹配以原始曲目 materialNo 为身份，保留音频规格、时长与一对一验证，不因 distPartNo 或曲名变化而漏判。
- 恢复搜索商品编号 packageId 回退，不把曲目编号当成商品编号；匹配标记与标题同排，Exact Match 使用主题绿色。

## v0.1.226

- mora 商品搜索和预览显示 AAC-LC/FLAC 规格，Catalog 仅显示商品级 distPartNo。
- 合并商品搜索与曲目搜索证据，利用本地索引及 Organizer 扫描快照显示唯一 Best Guess / Exact Match；关联仍需手动确认。
- mora 原始曲目身份统一使用 materialNo 与完整曲目 distPartNo，不使用 musicId 或猜测编号后缀。

## v0.1.225

- FLAC Manager 迁入独立可启停扩展，七项操作统一通过 Dispatch，移除旧后端路由。原图使用 Base64/Blob 保留原始字节及文件名；公共 Action 请求上限声明保留原预览/保存限制。
- 原生 FLAC Reader 与曲目文件快照归公共读取层，mora 与 Integrity 不依赖 FLAC Manager。原编辑、预览、保存校验和菜单位置保持，完整页面由公共扩展宿主管理。
- 不改数据库、音频格式、在线歌词及 Release Type 业务。

## v0.1.224

- 在线歌词搜索、网易云响应处理、保存及手动更新迁入 Online Lyrics 扩展，使用现有扩展启停和请求分发机制；保留原搜索按钮、移动菜单及弹窗行为。
- 本地 LRC 解析、双语显示、歌词偏移、配置和 FLAC Manager 保持原样。

## v0.1.223

- Catalog 使用已注册 Adapter 工厂按需构造客户端，通用服务不显式初始化 Apple 或 Qobuz；保留复杂 Handler 与通用 JSON API。
- 标准专辑元数据编辑器仅消费明确的 Set/Clear 字段操作及关联结果，在线候选缓存、字段匹配、关联前置流程和 ISRC 确认留在扩展。
- 统一 Release Type、标准元数据字段、公共 Mount/Settings Action 和 Catalog Action/FieldStatus；Python FieldResult 使用 dataclass 与 Enum，仅在服务响应处转为原有 JSON。
- 移除已废弃迁移脚本的测试入口，保留当前关联持久化测试和下载证据链；验证旧磁盘缓存不被读取或迁移。无运行时数据迁移、外部协议或数据库结构修改。

## v0.1.222

- Catalog 负责商品关联解析与规范化，标准专辑元数据只持久化结构化标识；去除通过 SQLite 连接定位 Provider 注册表的入口。现有 HTTP 关联参数、事务、JSON 存储格式和界面不变。
- Qobuz 客户端、连接设置、目录缓存与商品解析归入独立 Provider 公共模块；共享设置组件归入扩展共享目录，两个业务入口独立提供请求能力，原配置、缓存和任务证据位置不变。
- 删除 `manualOnly` 自动转换及写回，旧声明拒绝加载，失败重载保留已生效注册表。

## v0.1.221

- 艺术家详情主创专辑增加可选发行类别分组，默认平铺，仅存在多个非空分组时显示开关；未分类置于末尾，组内沿用原排序及专辑卡片。

## v0.1.220

- Composer 与 ISRC 推荐值可正式采纳并保存为曲目外置元数据，保留标签来源；当前字段保存及来源选择支持采纳，显式移除与一键清空仍有效，在线获取优先级和批量缺失判定保持原有规则。

## v0.1.219

- ISRC 不一致筛选合并标签与已保存、平台间两类诊断，支持二级筛选及现有字段明细入口查看逐曲比较；平台间使用已关联核心来源缓存，独立于来源规范及本地 ISRC。
- 公共商品预览与 ISRC 冲突确认统一使用标准字段映射，支持路径、Handler 和已有缓存的附加资源；平台间诊断匹配不使用 ISRC 自身作为身份依据。

## v0.1.218

- 标准元数据编辑器通过 Extension Host 调用扩展提供的在线获取和来源选项；在线来源角色、Genre 选择及 ISRC 确认留在扩展层，标准字段定义归入标准层。
- 一键清空仅作用于当前专辑或曲目页签，保留另一页签的草稿、原始标签、商品关联及缓存。

## v0.1.217

- 批量补全预览及实际写入接入共享 ISRC 冲突确认；按实际选中字段的来源汇总，取消不写入，后端核验已签名计划与确认状态。
- 编辑专辑元数据增加一键清空，保存时原子移除本专辑及曲目外置覆盖，保留原始标签、已保存商品关联及缓存。

## v0.1.216

- 专辑及曲目一键获取采用实际来源前检查原始标签与平台 ISRC；单项获取、商品关联、Organizer 和一键获取共用 UiDialog 冲突确认，取消不采用候选。

## v0.1.215

- 共用商品曲目列表的标题与 ISRC 分列对齐，增加行间距，窄屏标题可换行；保持原有序号与商品确认行为。

## v0.1.214

- 共用商品预览显示 Apple Music、Qobuz 曲目 ISRC；采用商品时比较匹配曲目的有效原始标签与平台 ISRC，存在冲突时确认后继续。Organizer 使用扫描时的原始标签，保留自动获取及批量补全流程。

## v0.1.213

- 批量元数据补全新增「ISRC 不一致」筛选，比较原始标签（含 mora 专用 UUID）与已保存曲目 ISRC，显示不一致曲目数，不修改任何元数据。

## v0.1.212

- 批量元数据补全新增 Partial 筛选，使用已关联核心来源的可用缓存识别本地曲目数量不足的专辑，显示本地／远程数量；保留原有筛选和补全行为。

## v0.1.211

- Provider 使用类型化业务角色 `core` / `supplemental`，集中管理常规流程与按需补充来源；已安装旧角色声明在配置加载时更新，现有字段、缓存及交互保持原样。

## v0.1.210

- 新增可选 OTOTOY Provider，仅在专辑介绍的手动获取窗口中使用。保存结构化 OG 与曲目 JSON，复用商品 ID、来源标记和缓存。
- Provider 支持稀疏字段声明，未声明字段默认不支持；`manualOnly` 来源独立于自动获取、来源规范、商品关联、一键搜索、批量缓存分类及 Organizer。既有三平台配置和默认来源顺序不变。

## v0.1.209

- 批量元数据补全新增「未缓存」页签，显示没有任何可用平台缓存的专辑；移动端五个筛选页签保持单行。

## v0.1.208

- 修正「已补全」筛选：仅显示至少一个平台有可用缓存且 Album 与 Track 可补全数量合计为 0 的专辑，排除未关联或仅有关联但无可用缓存的记录。

## v0.1.207

- 批量元数据补全页面以「已补全」替换「已关联」页签，按 Album 与 Track 可补全数量合计为 0 筛选；保留缓存状态、选择规则和编辑操作。

## v0.1.206

- 专辑及曲目发行日期仅接受完整日历日期，统一保存为 YYYY-MM-DD；同步更新输入提示。在线元数据和缓存补全不再使用仅年份的值，Organizer 独立年份操作保留。

## v0.1.205

- 平台商品关联标题行的「一键搜索」改为带搜索图标的无边框文字操作，采用自然行高，保持标题布局及原有查询逻辑。

## v0.1.204

- 缩小平台商品关联标题行右侧的「一键搜索」按钮，保持标题自然行高及原有查询逻辑。

## v0.1.203

- 平台商品关联的「一键搜索」移至窗口顶部专辑标题行，独立于平台页签和单平台搜索输入行；快捷填词及查询逻辑保持不变。

## v0.1.202

- 平台商品关联的快捷填词改为搜索关键词标签右侧的轻量文字链接，取消选中样式；一键搜索与单平台搜索同行，查询与手动关联流程保持不变。

## v0.1.201

- 平台商品关联默认使用当前专辑名称，搜索框上方提供专辑名、专辑艺人、专辑艺人加专辑名的轻量文字快捷填词；一键搜索以当前关键词并行搜索所有已启用平台，保留独立结果、超时重试及手动关联流程。

## v0.1.200

- 修复大小写或 Unicode 表示不同的别名在启动读取时被错误判定为同名冲突的问题。显式拼写归并以选定目标为解析终点，保留真正循环和多目标冲突校验；详情页与配置读取规则一致。

## v0.1.199

- 统一显式艺术家别名解析、冲突判断、作曲索引及搜索；历史隐藏身份进入可确认归并流程，保留源身份与头像引用，继承匹配头像的展示设置及两类置顶。
- 详情页与艺术家归类设置共用归并预览及确认，头像与展示设置冲突可选，过期预览重新确认。
- 失效曲目移除纳入最后一首曲目的专辑元数据、收藏及商品关联，事务内处理确认范围；曲目归并支持明确合并或保留旧专辑资料，校验曲目来源与商品关联；文件移动复用专辑资料迁移，冲突时回滚。
- 既有数据库结构不变。维护页与历史残留清理未纳入本版。

## v0.1.198

- 元数据编辑器初始曲目字段随共享字段顺序选中发行日期，获取窗口、批量预览及一键获取沿用统一字段顺序和中文标签。
- 批量补全仅选择有可补全字段的专辑，成功写入即取消选择；刷新剔除失效选择，停止和失败保留仍可补全的未完成项，跨页选择与计数一致。
- 缺少平台商品关联提示明确使用当前来源规范及有效 Provider 名称；新增平台参与规范后自动出现在提示中。批量空表列数随注册平台变化。

## v0.1.197

- 平台商品关联及共享元数据面板按 Provider 独立查询，搜索、获取、刷新设定前台 30 秒总时限，超时或失败提供原请求重试；迟到响应不更新候选。其他平台获取期间仍可切换并查询。
- mora 商品信息保留配信日期、Catalog、曲目数和原始位深/采样率，移除两项匹配计数。
- 来源获取规范与元数据编辑器共用字段顺序和中文标签。每个字段均使用选择器，可直接替换来源、添加后备来源、调整顺序或移除多余来源，候选取自已启用 Provider 的支持矩阵。设置页签与底部操作在滚动时保留。

## v0.1.196

- 来源获取规范直接使用单一 album / track 顺序表；可选来源由 Provider 字段能力动态生成，取消独立允许范围及运行时默认配置层。出厂预设只用于首次安装或主动恢复默认。
- 历史配置由外部一次性命令迁移，运行时严格使用现行结构。曲目多来源顺序按各曲目的有效候选和缺失状态处理，保存真实来源。

## v0.1.195

- 来源获取规范统一由 `source-policy.json` 的 allowed、defaults、profile 管理；三个获取入口共用生效顺序，旧 settings.json 不再参与来源决策。
- Metadata Manager 设置采用来源获取规范、Providers 和 Qobuz 连接设置三个持久页签；连接设置复用原表单，切换保留草稿，保存不关闭弹窗。
- Composer 与 ISRC 均以标签作为初始推荐，外置值优先；自动获取及批量补全按来源规范保存字段，确实缺字段可显式置空，获取失败或不支持保留原值。缓存补全保护已保存字段，不因原始标签而跳过 Composer 或 ISRC。

## v0.1.194

- 公共 Catalog 使用 Declarative Metadata Provider 注册表及用户可编辑的预制配置；明确专辑/曲目响应根路径与标准字段映射，复杂请求、认证、分页及计算字段复用具名 Python Handler，普通 JSON API 支持单请求配置注册。
- 统一14个标准字段的三平台映射，Description 取单一固定路径，mora 专辑发行日期固定 dispStartDate，mora/Qobuz 支持手动曲目日期，Genre 仅支持 Apple 英文响应；自动来源规范独立保存，默认顺序保持。
- Metadata Manager、批量补全、Organizer 使用公共 Registry；平台页签、来源、绑定和诊断动态加载，区分不支持、字段缺失与获取失败。获取失败保护既有草稿，缓存补全预览签名包含注册配置。

## v0.1.193

- 批量元数据补全搜索框采用公共搜索样式及明确控件高度；移动端标题区使用等宽设置和刷新图标，统计区双列排列，专辑卡片的三平台状态、字段统计与操作分行布局。

## v0.1.192

- 批量元数据补全默认进入「可补全」，筛选集中为关键词与关联状态页签；专辑列表增加原有「编辑专辑元数据」入口，编辑结束刷新补全统计。
- 未补全明细按专辑、层级、碟号与曲目显示具体字段、实际平台及原因，随勾选范围更新；补全预览保持事务校验。
- 手机卡片压缩选择区、平台状态与操作行，统一列表和预览的简洁文案，保留全屏预览和安全区适配。

## v0.1.191

- 批量元数据补全移动端采用专辑卡片、双列筛选、固定预览操作区；全屏预览支持 Album / Track 字段区折叠、字段值纵向排列和安全区适配，桌面表格及补全逻辑保持。

## v0.1.190

- 曲目扩展元数据新增 Producer（mora）和 Track Release Date（Apple），均无自动 fallback；接入单项获取、一键获取、缓存补全、Info 及 Producer 的 Track Credits。
- 批量补全预览按 Album / Track、碟号和曲目分组，字段勾选紧凑排列，滚动明细时保留确认操作。

## v0.1.189

- Metadata Manager 注册独立批量元数据补全页面，支持筛选、跨页选择、商品关联、仅缓存预览、字段选择和逐专辑事务补全，保留已有值及有效标签。
- 曲目新增 Arranger，多值字段固定 mora、无自动 fallback；不拆 Qobuz performers。单项获取默认选中来源获取规范的首选平台，保留三平台手动切换。

## v0.1.188

- 新增专辑 Record Label（mora）、Release Type（Apple 标题后缀与 isCompilation），曲目 Copyright（mora）、ISRC（标签优先、Apple 补缺）；Album Copyright 保持 Apple，其他自动来源规则不变。
- 延续手动三平台独立搜索，接入编辑器、曲目信息及 Track Credits；版权原文不拆分，ISRC 标签不受覆盖，Release Type 不参与分组或 Core 分类。共享 JSON 存储与原始缓存不变。

## v0.1.187

- Move association selection cancellation into the product preview header beside the raw metadata download action.
- Limit source acquisition policy to one-click metadata acquisition. All three catalog platforms are available for manual field searches and previews without automatic fallback; unsupported track fields cannot clear drafts.

## v0.1.186

- Allow discarding an individual platform product selection in the association dialog while preserving other pending selections, search results and saved associations.

## v0.1.185

- Recognize slash with or without surrounding whitespace in scalar Composer and Lyricist credits; honor protected names and preserve structured lists.
- Replace navigation between playback tabs within the same live or inspected context, retaining normal history when entering playback, changing inspected track, or returning to live playback via the player bar. Keep Queue and library navigation independent.

## v0.1.184

- Recognize spaced slash (` / `) in the shared Composer/Lyricist splitter so protected names remain intact at that boundary. Preserve explicit multi-value names and saved overlays.

## v0.1.183

- Normalize complete disc-local and release-wide track numbering on both sides of catalog matching; retain duration validation and one-to-one assignments.

## v0.1.182

- Add independent album favorites with a heart beside album playback and a favorite filter in the existing album list. Preserve favorites during complete indexed album moves.

## v0.1.181

- Keep explicitly selected catalog source tabs active in single-field acquisition when a product lacks the requested field; retain automatic source fallback before manual selection.

## v0.1.180

- Store composer pins independently from artist pins while keeping the shared identity, artwork and actions.
- Sort composers by available composed-track count and artists by distinct available album count within the current scope; keep role-specific pins first.

## v0.1.179

- Limit the shared artist/composer grid to six columns on desktop, with wider spacing and responsive wrapping.

## v0.1.178

- Add composer browsing and detail routes using the existing artist identity, artwork, list and detail components; derive composer memberships from effective metadata.
- Share frameless circular artist/composer cards across themes. Composer artwork uses only explicitly configured shared identity artwork, with a person icon otherwise.
- Filter composer playback, favorites and random playback by composer memberships; link Track Credits composer names to their details.

## v0.1.177

- Unify Composer, Lyricist and Track Genre: preview original tags before acquisition, overwrite with successful candidates, and explicitly clear missing track values on confirmed single-field or one-click acquisition. Keep Album Genre external-only and save drafts explicitly.

## v0.1.176

- Match tracks in confirmed releases by unique disc/track position and compatible duration without title annotation restrictions.
- Scope one-click acquisition to the active album or track tab; keep Genre and Composer editor values external-only.

## v0.1.175

- Allow one-click metadata acquisition with partial catalog associations; prompt only when no relevant product is linked and resume after a relevant association is saved.

## v0.1.174

- Retain fetched catalog product selections across provider tabs and commit all pending associations in one transaction; clear corresponding outer editor link drafts after confirmation.

## v0.1.173

- Normalize terminal track title annotations for catalog matching, including omitted album-version and secret-track markers and repeated suffixes; retain position, duration, ISRC and version-conflict safeguards.

## v0.1.172

- Add independent album and track genre browsing with deterministic responsive tiles and incremental derived membership.
- Resolve effective track metadata from saved overlays and exact Vorbis fields; add Track Credits using the shared playback backdrop.

## v0.1.171

- Scope track-tab one-click metadata acquisition and association preflight to track fields (mora and Apple Music); retain full acquisition on the album tab.

## v0.1.170

- Persist explicit platform association and unlink independently of unsaved album metadata; reuse saved Apple, mora and Qobuz identifiers across editor sessions.
- Show missing association prompts only after one-click acquisition is requested, inside the existing association dialog via Toast; remove the persistent editor notice row.

## v0.1.169

- Prefer confirmed catalog links over unconfirmed session candidates, indicate linked providers and reopen the linked product directly. Organizer year lookup reuses links and cache for a uniquely identified indexed album.
- Match mora continuous multidisc track numbers and Apple featured-artist title suffixes with position and identity checks, using the supplied egomaniac feedback responses for regression.

## v0.1.168

- Require confirmed platform associations before one-click metadata acquisition; open the missing provider in the existing association dialog, with an explicit linked-only option.
- Match mora multidisc tracks without disc numbers and Apple releases with different track counts using unique exact title and compatible duration; report all missing track fields individually.

## v0.1.167

- Lock album Copyright/Genre and track Genre to Apple Music, track Composer/Lyricist to mora; preserve Description and Release Date source profiles.
- Add one-click metadata acquisition in the album editor with shared catalog responses, conservative release matching, partial failure details and draft-only application.

## v0.1.166

- Limit album and track metadata source selectors to Apple Music, mora, Qobuz and Custom. New unassigned sources default to custom; existing platform sources are retained on edits.

## v0.1.165

- Compact the album metadata editor: align association management with the tabs, group source and acquisition controls, use full-width values and the existing Genre token editor, and present source selectors as muted text in both tabs. Keep provider settings, persistence and candidate selection unchanged.

## v0.1.164

- Remove the retired standalone cache migration entry point and its legacy migration tests; retain current metadata association regression coverage.
- Introduce an independently enabled Metadata Manager with per-field ordered provider settings, default mora Composer/Lyricist and Apple Genre/Copyright/Release Date, and Qobuz → Apple → mora Description. Share Catalog providers and cache with Organizer; keep Organizer's directory/year workflow. Remove the duplicate album-detail online lookup action. Preserve source on edits and allow explicit source selection.
- Store confirmed release identifiers in album_meta.identifiers, including identifier-only records. Migrate the old association table offline; preserve cache, album/track identity and lifecycle, and existing audio/downloader behavior.

## v0.1.163

- Align matched track titles and metadata candidates side by side in a compact preview. Align batch Genre controls with individual controls, omit redundant disc numbers for single-disc albums, and wrap options within the right column on narrow screens. Keep existing selection and extraction behavior.

## v0.1.162

- Apply selected nonempty matched track metadata candidates to existing values for all fields, with no overwrite switch. Preserve complete Apple song Genre candidates and share album Genre selection defaults; support per-track and batch category selection without assigning categories absent from a track.

## v0.1.161

- Composer batch acquisition replaces existing values by default and hides its overwrite checkbox. Lyricist and Track Genre retain their opt-in overwrite control. Unmatched or empty candidates leave existing data unchanged.

## v0.1.160

- Extend shared track metadata with Lyricist (mora lyrics field) and independent Track Genre (Apple Music JP English song categories). Add field selection to the compact album track editor, reuse the existing token input, cached product responses and matched-track preview, and preserve separate values and sources through saves and track merges. No database schema changes.

## v0.1.159

- Store complete shared Apple, mora and Qobuz metadata responses in SQLite, with atomic raw/context writes, account and locale isolation, and persistent confirmed per-album product links. Reuse linked cache on reopening; keep downloader task evidence and download/tagging behavior unchanged. Provide an explicit offline migration command for old file caches and schema, without a runtime legacy cache path.
- Default Copyright to Apple Music JP. Replace Composer textareas with single-line token inputs, preserve literal punctuation in manual names, align compact track rows and source labels, and retain visible dialog header/footer on long lists.

## v0.1.158

- Fix mora Composer matching for single-disc releases with omitted disc numbers, and validate the supplied track duration in seconds. Preserve trusted ID matching and reject ambiguous multi-disc positions.

## v0.1.157

- Read Qobuz track Composer exclusively from composer.name, matching the Downloader tag source. Remove role parsing and role-conflict preview from the Organizer; missing composer fields remain empty.

## v0.1.156

- Add shared per-track Composer metadata with multi-value names, original tag fallback and explicit overrides. Expand the album metadata dialog to 720px with album and track tabs, complete-album editing, Apple Music JP default, mora/Qobuz alternatives, matched-track preview, selective fill, and transactional save. Reuse full-response caches and preserve original audio, existing Genre, copyright, and album layout. Transfer saved track metadata during internal relocation and confirmed unavailable-track merges, and remove it with permanently deleted index records.

## v0.1.155

- Add optional multi-value album Genre editing, Apple Music JP as the default lookup source with separately cached English album attributes, Qobuz leaf genre lookup, candidate selection and Unicode case-insensitive deduplication preserving the chosen spelling. Show saved genre names beside the album source. Retain full Japanese metadata, the shared cache, existing plugin settings and album footer. No schema or audio-tag changes.

## v0.1.154

- Move album release date, full track count and localized duration below the track list and pagination. Add optional album copyright editing and online lookup for mora, Apple Music and Qobuz, using existing field mounts, full-response caches and JSON storage. Display saved copyright below the album totals; preserve source and audio quality in the hero.

## v0.1.153

- Move Qobuz metadata connection settings to Album Organizer in plugin management, using the existing extension host and shared settings dialog; keep the three source choices and Downloader settings unchanged. Combine album source, date, full track count and localized total duration in one information row. Keep album introductions to two lines with an inline expansion action; show attribution in the full introduction and editor rather than a separate summary row.

## v0.1.152

- Add Qobuz album metadata lookup, authenticated keyword search and exact album ID lookup to Album Organizer; reuse the existing field result callbacks and retain description attribution. Share Qobuz connection settings and the settings dialog without coupling extension lifecycles. Use a common metadata cache for mora, Apple Music and Qobuz, populate it during Downloader previews, and reuse validated historical task evidence for metadata-only lookups. Preserve immutable download task snapshots and existing download authorization. No database or file-tag schema changes.

## v0.1.151

- Add album metadata editing and display for description and album release date only, with independent JSON-backed album_meta storage. Reuse the existing extension host and Album Organizer metadata panel through optional result callbacks and two field mounts. Cache full successful online responses within the editing session and on disk, and support explicit refresh. Preserve local file tags and album identity rules; migrate saved metadata for whole-album one-to-one internal moves and reject conflicts. No local tag mapping or track metadata.

## v0.1.150

- Allow an existing standalone artist name to be merged from the alias dialog after explicit confirmation, reusing the existing artist-rule merge path. Preserve protection against aliases owned by other identities and refresh confirmation when the draft or candidate set changes.

## v0.1.149

- Share artist name and alias matching between global search and ordinary artist, album, track and favorites searches, including random selection with active filters. Add per-artist alias editing in the existing artist detail action menu, using the current artist rules and conflict protection. Show the complete available album track count and duration using the existing aggregate, independent of track filters and pagination.

## v0.1.148

- Remove the redundant playlist batch toolbar divider and increase the leading checkbox inset, keeping the header and row controls aligned on narrow and wide layouts.

## v0.1.147

- Use the shared styled file picker for collection imports. Align favorites export with the selected list order and preserve stored playlist order, using one track-order implementation. Add optional playlist batch selection, select-all, add-to-playlist and transactional removal without changing the collection file format or database schema.

## v0.1.146

- Add standard JSON and M3U8 import/export for playlists and favorites. Use the flat collection schema, independent exact library/path and three-field Metadata matching, absolute-path-only M3U8, explicit candidate selection and transactional collection writes with duplicate skipping. Reuse existing collection menus and dialogs; keep the database schema unchanged.

## v0.1.145

- Display global-search artists as frameless horizontal rows on mobile (64px circular avatar, name and count to its right) in both All and Artists tabs. Keep desktop and album geometry and shared artist actions unchanged.

## v0.1.144

- Align global search card geometry with the standard album grid in every category. Present search artist avatars without outer card borders or backgrounds; preserve existing card actions and ordinary library pages.

## v0.1.143

- Replace the Banner search destination with unified metadata search across artists, albums and tracks. Add grouped previews, counted categories, paginated results, literal Unicode/alias matching and stable relevance ranking while retaining distinct album and track versions. Reuse existing library cards, track actions and artist credits; preserve search snapshots and scroll across detail navigation with revision invalidation and independent retries. Keep local page and directory searches unchanged; no schema or dependency changes.

## v0.1.142

- Add create-directory, rename and move actions to file-directory context menus, including unindexed files and cross-library search results. Reuse MusicLibraryPicker and the shared relocation transaction; preserve directory contents and indexed personal data, reject conflicts and unsafe paths, refresh search snapshots and follow relocated browse paths.

## v0.1.141

- Keep physical parent navigation and return-to-search as two independent actions in the existing parent row. Restore in-memory search results, scope, group collapse and scroll across directory navigation and history, resume unfinished groups and refresh stale snapshots on library revision changes.

## v0.1.140

- Add all-library, current-library and current-directory filename searches. Group all-library results by configured root with sticky, collapsible headers, independent loading/retry and bounded concurrency. Preserve directory browsing and row actions; navigate and operate on the actual result root and restore search through history.

## v0.1.139

- Link existing artist credits to Artist Identity detail pages across album, track, favorite, playlist, home and playback views. Preserve visible credits and separators, add a thin hover underline, isolate link clicks from playback, and resolve restored queue/download credits against the current library revision. Offline-only credits remain plain text.

## v0.1.138

- Simplify Signal Path around the actual source, conversion, transport, stream, media engine/state and preferred output rate. Retain HTMLAudioElement and HTTP Range; distinguish direct, converted, local and cached resources, omit duplicate/unknown fields, and remove the persistent Bit-perfect notice. Keep playback and output probe behavior unchanged.

## v0.1.137

- Increase sidebar lyric translation spacing by 15% and inter-group spacing by 20%; dim inactive lyric groups to 65% opacity. The standalone lyrics page is unchanged.

## v0.1.136

- Preserve continuous sidebar divider tracking while allowing the compact horizontal Now Playing layout during dragging as well as at short viewport heights. Keep the divider available for reverse dragging and the existing handle-free feedback.

## v0.1.135

- Restore continuous Now Playing divider dragging from the rendered cover size; only actual sidebar height triggers the compact layout. Retain the handle-free divider and other v0.1.134 changes.

## v0.1.134

- Share the queue footer between Up Next and the full queue, use the same responsive identity layout for vertical drag and window resize, and replace the grip with the folder-tree divider feedback.
- Distinguish Play Next from Append to Queue across existing queue actions; preserve the actual playback order in sequential, fixed-shuffle and rolling-shuffle modes.
- Reopen Album Organizer with a fresh scan unless an organization job is still running.

## v0.1.133

- Resize the Now Playing cover area with a session-local horizontal divider, retain compact layout, and refine the Up Next count summary. Highlight the originating folder context menu target without changing navigation. Preserve the last output reading during deferred refresh and update before playback startup.

## v0.1.132

- Move output preference probing to the common media playback startup path. Wait for the temporary AudioContext to close, reuse the browser-session cache, invalidate on device changes or manual refresh, and make Signal Path read-only with respect to audio probing. Guard pending starts against pause, resource replacement and mode changes.

## v0.1.131

- Remove date from album identity while retaining source, root and existing release identifiers. Forced reindex updates album membership without changing track IDs or entry dates.
- Sample large random playback sources in bounded batches; preserve small and manually created fixed queues, refill with recent-history exclusion, and bound queue display using actual playback order.
- Separate structural queue saves from cursor/listening/progress checkpoints; preserve the last committed session on storage failure.

## v0.1.130

- Persist library creation time and album entry dates in dedicated SQLite metadata tables; track entry dates remain independent of file modification time.
- Use the stored dates for recent additions, including album/track/favorite/playlist sorting. Preserve entry dates through rescans, metadata edits, confirmed relocation and record merges. Maintain album dates transactionally on track changes.
- Use the canonical library schema directly, without runtime migration or schema version assignment. Existing databases require the separate one-time maintenance command.

## v0.1.129

- Reduce the split Play dropdown width by 20%, preserving all other styles and interactions.

## v0.1.128

- Simplify the split Play control to a single rounded surface with no divider or inset overlays. Each action has a full-height, more visible hover/press state; preserve keyboard focus, disabled state and the existing action menu.

## v0.1.127

- Refine the split Play button aesthetics: replace the harsh center rule with a shorter soft divider, keep the two hit areas visually integrated, and use subtler per-side hover/press overlays so the control feels less cheap while preserving the current menu behavior.

## v0.1.126

- Fix the split Play menu styling anchor: use a real wrapper around the multi-root action menu. Keep both hit areas aligned and give each its own theme-consistent hover, press and focus feedback.

## v0.1.125

- Keep the split Play control visually unified during hover, press and menu expansion; preserve separate actions, visible keyboard focus and touch behavior.

## v0.1.124

- Render the split Play control as one primary surface with an inset divider and theme-consistent hover, focus and disabled states. Preserve the existing playback menu and actions.

## v0.1.123

- Persist list and per-entity filters in browser storage without putting sort in page URLs. Keep searches and explicit contextual queries temporary; remove the shared preference eviction limit.
- Add a split Play button with Shuffle Play to tracks, favorites and playlist detail, using all matching tracks and the existing action menu.
- Shuffle queue entries without replacement per cycle, preserve the original queue order and restore the shuffle cursor; synchronize Previous, Next, queue edits, Up Next and prefetch with the actual order.

## v0.1.122

- Place the double-empty Signal Path card at the top of the lower sidebar pane, before its view header. Keep the cover size unchanged and allow the lower pane to scroll when space is limited.

## v0.1.121

- Center the sidebar queue/lyrics empty states with icons. Restore the original themed Signal Path card only when both are empty, with a compact empty region and a one-time lyric resource lookup when needed.
- Avoid the native hyperlink ancestor in touch artist cards while retaining existing context-menu and tap navigation; preserve real desktop links.

## v0.1.120

- Expand desktop search inline in the toolbar, retaining the mobile search popup. Remove the unused bottom padding from the Now Playing sidebar.
- Suppress native touch selection and image dragging in context-menu targets, preserving text editing and normal scroll/tap behavior.

## v0.1.119

- Collapse global search to a button and remove the redundant Now Playing sidebar status row. Retain the default queue and existing playback behavior.
- Compact mobile artist actions, widen mobile track-information cards, and separate mobile FLAC file, block and detail panels. Replace raw artist/organizer selects and FLAC checkboxes with existing themed components.
- Reuse existing context-menu handlers for touch long-press; cancel on scrolling/movement and prevent the subsequent accidental click.
- Exclude dot-prefixed media files and subdirectories from scanning, folder browsing and applicable media operations; preserve physical files and application-internal files.

## v0.1.118

- Default the Now Playing sidebar to Up Next and place the queue icon before the synchronized lyrics icon.

## v0.1.117

- Keep the Now Playing cover and track identity fixed, switch between synchronized lyrics and a scrollable queue with compact icons, and resize the cover in short windows. Remove the redundant sidebar quality and lyrics/info buttons. Align the desktop panel and main-column breakpoints to prevent overlap.

## v0.1.116

- Reduce the divider spacing below collapsed sidebar lyrics and increase spacing between bilingual lyric groups by 20%.

## v0.1.115

- Increase the sidebar lyric viewport and center bilingual lyrics using accent text only. Keep collapse, manual follow, seek and the full lyrics view unchanged.
- Remember discovery filters and per-entity album, artist and playlist display preferences in browser storage. Preserve explicit library query links and manual playlist order.
- Add an independent desktop Home Now Playing panel toggle; default to the existing full-width Home layout.

## v0.1.114

- Add a collapsible compact synchronized lyrics panel to the Now Playing sidebar. Share lyric state, offset, seek, rendering and follow behavior with the full lyrics view; preserve its layout and tools. A collapsed or hidden sidebar does not load or follow lyrics.

## v0.1.113

- Unify online track/queue resume and persisted playback session identity; explicit queue restarts and completed repeats start new sessions.
- Separate actual listening duration, effective plays and last listening timestamps; persist immutable timed intervals and retry unacknowledged online reports across reloads.
- Clip listening intervals against rolling home filters and count threshold crossings in their actual period. Keep existing recorded history at its original timestamps; upgrade the statistics schema on startup without deleting records.
- Offline statistics and lyric handling unchanged. Rebuild frontend and restart backend together; back up the existing library database before upgrade.

## v0.1.112

- Reset the Home activity carousel after the leading album changes and preserve manual paging on timing-only refreshes; retain existing recent album queries.

## v0.1.111

- Distinguish music-library roots with disk icons and add compact recursive filename search in the current folder tree.
- Reuse the filter/sort menu for artist scope and starred artists, track and favorite ordering, and playlist display ordering without changing saved manual positions. Use existing mtime, favorite timestamps and play-event counts.

## v0.1.110

- Open recent album artwork and titles in the album detail page. Add artist name search and album sorting by Album Artist, album title or latest mtime. Reduce the artist pin border in Light only.

## v0.1.109

- Preserve relative Home activity labels and display absolute recent album dates as yyyy/mm/dd and hide duplicate album-list summary cards by commenting out their template. Keep the existing mtime-based activity query and Home startup routing.

## v0.1.108

- Group Home recent activity by Album ID, use the latest indexed file modification or recorded playback time, and retain direct album playback and detail navigation.
- Arrange three listening rankings side by side on wide screens, use full width in expanded rankings, and show recorded durations to the second. Keep existing play events and other tabs unchanged.

## v0.1.107

- Add the approved Home dashboard with library counts, recent activity by file mtime or recorded playback, and period-based listening rankings. Keep other library views unchanged.
- Accumulate qualifying online playback time in the existing session record without increasing the original play count; preserve Offline routing and use existing cover/player services.

## v0.1.106

- Register FLAC Manager Structure Validation as an on-demand mora extension action; keep the existing layout and validation rules, hide the action when disabled.

## v0.1.105

- Store Organizer source rules solely in editable JSON; initialize the data file on first use, remove reset and in-code defaults.
- Share online metadata search, preview and raw download across Organizer and album actions; support mora and Apple Music JP with complete track pagination and explicit year confirmation. Reuse Apple catalog transport and token lifecycle.

## v0.1.104

- Recognize already-organized files by actual directory-entry identity, including filesystem path aliases; keep distinct hard links and occupied destinations blocked. Label unchanged files in Organizer previews.
- Share thin, theme-colored scrollbars across the application, including dialogs and nested file previews.

## v0.1.103

- Limit Organizer default streaming rules to the specified URL hosts, group per album directory rather than per-track identity fields, and require explicit confirmation for inconsistent sources.
- Float mora notifications without moving the form; report unknown audio specifications explicitly.

## v0.1.102

- Align Organizer form controls, use editable initial source rules as the sole detection path, and show mora name-search results and metadata feedback at the top with raw JSONP download.
- Require a complete backdrop pointer gesture before closing the shared dialog to preserve input drag selection.

## v0.1.101

- Use tag-based Organizer source recognition and exact user-defined labels; remove implicit directory-source aliases and folder-name inference.

## v0.1.100

- Add Album Organizer as a directory/root-only extension: FLAC album grouping, configurable source rules, destination and file preview, explicit mora candidate confirmation, and confirmed relocation with result reporting.
- Reuse the existing personal-reference transfer and index writer for explicit file location changes. Preserve companion lyrics, copy unambiguous covers, and retain the latest confirmed plan and job record.

## v0.1.99

- Restore the original compact all-artists switch styling from v0.1.96. Preserve discovery-scope counts and neutral photo actions.

## v0.1.98

- Keep Avatar identity actions neutral and frosted, including Play and pinned states. Improve the separate artist discovery switch contrast in both themes.

## v0.1.97

- Count artist card tracks using the selected discovery scope, deduplicating primary and performing memberships in all-artists mode. Keep detail playback and track filters aligned with Track Artist.
- Refine the all-artists switch with theme-aware selected, hover and focus states.

## v0.1.96

- Share the Lyrics frosted-glass theme palette for Artist photo controls and all Avatar actions, including Play. Keep Banner actions below the photo on their normal theme styling.
- Hide the entire presentation switch when custom artwork is unavailable; keep the shared artwork menu and default Avatar mode.

## v0.1.95

- Use a shared full-viewport image overlay for Artist photo previews, with uncropped image fit, backdrop/close/Escape dismissal and keyboard focus restoration.
- Use application theme tokens for Artist mode switch, menu trigger and Avatar action buttons. Preserve the current media-area height and presentation settings.

## v0.1.94

- Match the full Banner photo area to the Avatar background height, preserving the Avatar composition and shared toolbar position. Keep Banner identity and actions below its photo.

## v0.1.93

- Default artist presentation to Avatar, require custom artwork for Banner, move crop/blur controls into the shared action menu, and align header height and toolbar placement across modes. Preserve saved settings and lower detail sections.

## v0.1.92

- Add server-persisted Artist Banner crop position and Avatar presentation with adjustable background blur. Default to cover with an upper focal position; view the uncropped photo in an overlay and use the shared artwork menu for replacement. Preserve lower detail sections, artwork originals and list avatars.

## v0.1.91

- Add an Artist Identity detail page with high-resolution artwork, primary albums, favorite track cards, appearance albums and links to the existing Track Artist filters.
- Default artist discovery to Album Artist relationships; allow all artist identities with current primary or track membership. Rebuild both derived relations from existing indexed tags and update them through the existing scan and metadata write path.
- Share album cards and artist actions between existing lists and the new detail page; preserve original artwork, pins, alias rules, collection actions and Offline workspace boundaries.

## v0.1.90

- Preserve the shared checkbox layout in dialogs and remove two redundant unavailable-removal notices.
- Allow explicit unavailable-record merges to a verified same-file index after case/Unicode path spelling changes; keep different live files protected and preserve existing target validation and personal-data transfer. Distinguish present files without an available index from path aliases. No schema, Track ID, scan or Offline changes.

## v0.1.89

- Add confirmed single and multi-selection removal of unavailable track records, plus one-click cleanup in library settings. Filter unavailable records by the presence of any personal data and preserve cross-page selection.
- Restrict default cleanup to missing files in accessible configured roots or removed roots. Protect offline roots, present files and uncertain paths; explicit selection can remove still-unavailable records after confirmation. Revalidate selection and personal-data count at execution.
- Clear user-owned track references and track indexes atomically and publish the existing collection refresh event. Preserve music files, Offline downloads, normal track actions and merge behavior. No schema or scan changes.

## v0.1.88

- Allow explicit unavailable-record merges from removed or offline roots while protecting readable live sources and validating the selected target.
- Expand the unavailable-track dialog to available viewport space, show 100 records per page and preserve the page after merging; correct dialog CSS precedence and improve comparison path layout.

## v0.1.87

- Add an explicit merge action for unavailable tracks and a searchable, paged unavailable-track dialog in library settings. Reuse exact artist/title version lookup and allow manual target search; preserve the existing version popover and normal-track actions.
- Merge favorites, playlist references, playback events and lyric offsets in one transaction, retaining the selected available track and earliest playlist position. Validate missing source, accessible root, unchanged target and offset conflicts; leave source files and Offline downloads untouched. Notify Online clients through existing SSE. No schema, Track ID, hash or scan changes.

## v0.1.86

- Move the normal full-library scan command from library page headings into the Online banner beside search. Add scoped scan commands to the existing folder context menu and saved music-root rows; keep explicit settings scans and save-and-scan behavior.
- Use a single scan implementation with optional root and directory scope, exact indexed path bounds, per-directory artwork fingerprint caching, DirEntry traversal, and no per-track updates for unchanged available rows. Preserve forced rescans, source/artist indexing, original files, SSE completion and Offline separation.
- Refresh only the published album directory from Qobuz completion. Reject invalid or symlink directory scopes; preserve out-of-scope records and avoid missing-file inference after traversal failures.

## v0.1.85

- Replace permanent Online Session scan polling with one authenticated same-origin SSE channel. Start scans asynchronously and push current state and completion; restore state and refresh the library on connection/reconnection.
- Bound SSE to four subscriptions in the existing single-process server; block idle subscribers, coalesce progress, send heartbeat comments, release subscriptions on disconnect, and back off failed connections. Offline remains disconnected.
- Preserve scan scope/algorithm, progress UI, REST command/status endpoints and existing deployment configuration. Based directly on v0.1.82; no synchronous scan waiting or intermediate v0.1.83/v0.1.84 changes required.

## v0.1.82

- Present directory access failures inside the file pane, with a compact retry icon in the tree and a shared retry action. Distinguish unavailable roots from other load failures and preserve the original diagnostic.

## v0.1.81

- Mount Qobuz new-task and settings controls in the existing extension page heading. Keep the full-width stepper without an extra toolbar row.

## v0.1.80

- Open the new-album workspace when no unfinished Qobuz task remains. Keep completed jobs in a separate collapsed history and preserve explicit access to completion details.
- Move new-task and settings actions outside the stepper panel so the stepper spans the entire content width.

## v0.1.79

- Make the Qobuz stepper navigable: inspect reached steps without replaying operations, follow the live stage, and preserve per-task publication drafts while switching views.
- Show album lookup only for new tasks; add an explicit new-task action and compact progress in the collapsed task list. Keep the existing serial worker and active-only polling.
- Show absolute destination paths in MusicLibraryPicker, wrapping long paths on narrow screens; remove the duplicate joined destination preview.

## v0.1.78

- Replace the Qobuz root selector and inline folder list with a reusable MusicLibraryPicker dialog backed by the existing core stats and folder endpoints. Browse roots and nested directories, confirm the current folder, or cancel without changing the destination.
- Use compact theme-aware directory rows and thin scrollbars; remove Qobuz-specific duplicate library browsing actions.

## v0.1.77

- Use a single Qobuz workspace with a reusable four-step indicator, bounded per-track queue, and inline publication controls. Keep other jobs in a collapsed list.
- Show exact per-track metadata on demand, lazy-load subdirectories with thin scrollbars, and remove the redundant authorization checkbox.
- Keep track identities and completion states stable across progress updates and retain optional networking dependencies and active-only polling.

## v0.1.76

- Make Qobuz network dependencies optional and import requests only when constructing a network client. Report missing dependencies within the plugin; keep local tasks, publishing and server startup independent.

## v0.1.75

- Restrict Qobuz task polling to active jobs, refresh on task actions and navigation, and clear timers on unmount.
- Add a persisted Qobuz-only HTTP/HTTPS/SOCKS5/SOCKS5H proxy setting, inherit environment proxies when empty, and use current form settings for discovery and connection tests. Include SOCKS dependencies and actionable invalid-proxy errors.

## v0.1.74

- Add Qobuz Downloader as an independent extension page with cached manual API settings, Web Player App ID discovery, Secret candidate selection and catalog language feedback.
- Add an isolated persistent download queue, per-track byte progress, pause/resume, and explicit second-stage tag/publish confirmation into a selected music-library folder.
- Preserve the supplied Qobuz tag rules, derive names from actual FLAC specifications, and retain evidence and logs with optional post-publication raw-audio cleanup. Add requests dependency.

## v0.1.73

- Center the Apple artwork preview loading indicator with a compact theme-colored spinner; retain compact empty states and the existing image and action layouts.

## v0.1.72

- Make Apple artwork search and preview states compact, display rounded images without letterbox backgrounds, and place the close and apply controls on a single aligned action row. Other extensions retain their standard dialog footer.

## v0.1.71

- Add an independent Apple Music artwork extension to the Artist context menu, with name search, direct URL preview and confirmed original PNG download.
- Reuse Artist Identity original-byte storage and preview generation; raise artist-avatar limits to 150 MiB and 100 megapixels without changing album artwork scan limits.

## v0.1.70

- Route all built-in extension business actions through one authenticated JSON dispatch endpoint; remove extension-specific Blueprints and route adapters.
- Apply enable/disable immediately, persist configuration, drain admitted calls, cancel and join scanner workers before releasing services; retain compact management status labels.
- Preserve scan result schemas, per-track progress, 900 ms polling, cross-page search, cancellation, and existing Demo dialog/pages.

## v0.1.69

- Add built-in extension management in Settings with compact status labels and immediate menu, navigation and component availability updates.
- Persist enabled state separately and skip disabled extension factories and Blueprints at backend startup.

## v0.1.68

- Support optional standalone extension pages through a generic route and page host, including declared URL context and context-free navigation entries.
- Keep the existing Demo dialog; add a track-context Demo page and a context-free library roots / immediate folders Demo page using existing APIs.
- Keep existing scan plugins, backend registration, settings and playback unchanged.

## v0.1.67

- Add case-insensitive Unicode-aware title and filename search to both scan reports, applied before pagination and combined with the existing result filter.

## v0.1.66

- Add independent mora metadata audit for albums and recursive folders, with exact tag templates, integer Padding formula and complete block layout checks.
- Share read-only metadata parsing, scan lifecycle and report layout; use the same mora rules in FLAC Manager and keep audio integrity focused on FLAC/PCM integrity.

## v0.1.65

- Allow the Now Playing cover to toggle to an associated custom Artist Identity avatar and back, only when one is available.
- Refine integrity progress height and corner radius; omit the completed-report caption.

## v0.1.64

- Size the integrity dialog to its content before scanning and for short reports; cap long reports at the existing viewport limit.

## v0.1.63

- Fit the integrity report dialog to the viewport, scroll results independently, and refine progress sizing and scrollbar styling.

## v0.1.62

- Defer Signal Path output probing until playback is idle, share device preferences across tracks, and invalidate the cache on device changes.

## v0.1.61

- Improve integrity progress presentation with a thicker rounded track and prominent percentage.
- Remove terminal cursor/progress artifacts from FLAC diagnostics and explicitly identify unset PCM MD5 warnings.

## v0.1.60

- Publish completed integrity results as native FLAC output arrives, retaining batched verification.
- Accept successful batch exits when per-file success statistics are absent; retain diagnostics for inconclusive failures.
- Replace range-only report pagination with compact numbered page controls and result counts.

## v0.1.59

- Add generic `album.actions` and `folder.actions` extension mounts to the existing three-dot menus.
- Add a read-only Audio Integrity extension with recursive directory and whole-album scans, native FLAC header/mora checks and batched `flac -t`/PCM MD5 verification.
- Add a shared responsive report dialog with progress, cancellation, status summaries, filtered paginated results and diagnostic details.

## v0.1.58

- Add explicit frontend/backend extension registries, online session availability and a shared dialog host.
- Add the `track.actions` mount and a read-only Demo extension that displays indexed information for the selected track.

## v0.1.57

- Add indexed Artist Identity with literal separators, protected names and alias merging.
- Store pin state and custom avatar references on the identity; use ID-based artist queries and actions.
- Refresh artist membership through the shared library index path and rebuild it from stored tags when rules change.

## v0.1.56

- Add persistent artist pins with alphabetical pinned-first ordering and an avatar star indicator.

## v0.1.55

- Add artist avatar context-menu upload, original download and removal with reference-aware image cleanup.

## v0.1.54

- Align PCM verification text and status; simplify structure validation to a status list with failure-only details.

## v0.1.53

- Apply identical compact mobile header spacing to all four playback detail pages.
- Compact FLAC Manager toolbars on desktop and align verification results with colored status tags and readable expected values.

## v0.1.52

- Pin compact mobile lyric metadata above the scrolling lyrics and reduce header spacing.
- Align mobile album artwork and title; use shared action and track filter menus on album detail.
- Align compact track table headers with their corresponding controls and text.

## v0.1.51

- Use compact playback navigation icons alongside the track breadcrumb; show the current page in the top bar.
- Align download capacity and collection descriptions, and increase desktop library statistics spacing.
- Remove the reserved playback scrollbar gutter, extend blurred cover edges and simplify the mobile lyric menu surface.

## v0.1.50

- Align desktop lyric controls, refine the floating glass menu, and scale blurred cover backgrounds to 1.12.
- Align collection counts with their headings and simplify page headings and descriptions.

## v0.1.49

- Refine blurred cover scaling and translucent playback badges, give lyric follow and track information controls a defined button state.
- Replace the mobile lyric toolbar with one frosted floating menu, retaining search, follow and all lyric actions.

## v0.1.48

- Add an optional, disabled-by-default blurred cover background for the playback and lyrics views.
- Restore separate shuffle and repeat buttons, move favorite to cover shortcuts, and group track information actions.
- Share lyric tools between desktop and mobile; keep search and follow outside the menu.

## v0.1.47

- Consolidate download bulk actions and remove duplicate mode switches.
- Group cover playback modes and move collection actions into compact controls.
- Consolidate desktop lyric tools and keep mobile tools at the bottom.

## v0.1.46

- Move output refresh to the OUTPUT step; group playlist actions in a shared more menu.
- Simplify favorites heading and keep available-version lookup for unavailable records in the track action menu.
- Align downloaded tracks with library table styling, search, selection and row actions.

## v0.1.45

- Remove local CoreAudio diagnostics and restore browser-only output probing.
- Simplify track information labels, add date fallback and display stored FLAC audio MD5 and vendor string without modifying files.

## v0.1.44

- Keep local output display focused on device name, sample rate, channels and transport; retain resampling indication and underlying diagnostics.

## v0.1.43

- Read local macOS default output through CoreAudio HAL in Signal Path, with loopback-only access and browser fallback.

## v0.1.42

- Simplify Signal Path labels and remove redundant explanatory text while preserving playback and output diagnostics.

## v0.1.41

- Probe the default output preference on Signal Path without changing playback, and distinguish format support predictions from actual media readiness.

## v0.1.40

- Preserve the original first bracketed directory source label when platform metadata does not match.
- Persist per-track lyric timing adjustments in SQLite and restore them with lyrics without changing LRC files.

## v0.1.39

- Distinguish browser caching from original file downloads in menus and use the shared icon button for mode switching on desktop and mobile.

## v0.1.38

- Separate network and local resource strategies from the shared player, and isolate complete-file caching as a network extension.
- Move offline startup, session lifecycle and UI integration into the offline feature; retain an independent default online workspace.
- Isolate the public HTTP shell and Cookie policy in a dedicated backend module.

## v0.1.37

- Center the main play/pause icon on mobile playback screens.

## v0.1.36

- Keep the public offline shell independent of Flask session Cookie refresh; preserve normal API authentication and renewal.
- Remove automatic shell prefetch on login and obsolete URL conversion and mode-switch callbacks. Refresh the shell through the explicit playback cache setting.

## v0.1.35

- Reuse the shared select inside modal dialogs; close the download confirmation on submission and link the shared toast to Downloads.
- Show saved/queued status in track menus and reject duplicate downloads before queueing.
- Keep the production shell at the root document, use hash navigation within the shell, and switch modes without a new document navigation.

## v0.1.34

- Start browser downloads in an in-place quality/progress dialog from the music library.
- Keep downloads running across in-app navigation; Downloads manages saved tracks and download tasks only.
- Move offline shell refresh and temporary cache cleanup into playback cache settings.

## v0.1.33

- Add an HTTP offline music library using IndexedDB, with independent download quality and a dedicated Downloads view.
- Reuse the existing player, queue, playback controls, lyrics, metadata and signal path across modes.
- Keep Range 206 as the default and provide optional full-track temporary buffering.
- Cache a self-contained build of the same Vue application for offline startup; preserve the normal online entry and authentication.

## v0.1.31

- Keep the desktop sidebar logo square at intermediate viewport widths, with flexible brand text.
- Retain the bottom divider on the final file-browser row.

## v0.1.30

- Restore library scroll positions and previously loaded item counts per route/query during navigation; reload data through existing APIs.
- Remove the desktop web app icon outline and shrink its waveform by 20%; retain the iOS touch icon.
- Lighten filled form controls in light mode without changing other surfaces.
- Reduce original lyric text by 10% and increase translations by 5% across desktop/mobile and active/inactive lines.

## v0.1.29

- Light outline treatment for the compact playback quality selector.
- Add original-file attachment downloads only in the file browser audio menu.
- Show a small book icon for exact artist/title matches across the available library, including different albums; open a version list with album links.

## v0.1.28

- Persist the playback queue, active track, position, shuffle and repeat locally. Restore paused after authentication; defer loading audio until explicit playback.
- Restore the last folder route when returning to the file browser.
- Add a global, remembered Now Playing sidebar toggle on desktop; keep dedicated wide views and mobile unchanged.
- Add rounded transparent desktop web app icons while retaining the existing iOS icon.

## v0.1.27

- Compact track/favorites toolbar: integrated search, one filter/sort menu and play action. Move count to the heading; remove page-wide queue and playlist actions, retaining per-track actions.
- Existing server-side sort options and query behavior retained.

## v0.1.26

- Restore v0.1.22 desktop lyrics layout and controls.
- Mobile-only collapsible lyric tools: remove the entire bar from layout when closed, leaving a floating disclosure.

## v0.1.25

- Add collapsible lyric toolbar with a compact disclosure button; reduce control height from 36px to 34px.
- Keep offset, translation and follow state across toolbar collapse, and retain mobile lyric scrolling.
- Set mobile viewport scaling preferences while retaining viewport-fit=cover.
- Add an online-only standalone web app manifest and app icons for home screen / Chrome installation; no service worker, API cache or offline storage.

## v0.1.24

- Separate mobile lyric content scrolling from the persistent one-row lyric toolbar; align source tags and compact collection controls.
- Keep translation, online search, follow and ±0.25 s offset available while scrolling.

# RESONANCE · v0.1.23

Commit: `fix(lyrics): allow full mobile lyric scrolling and compact controls`

- 手机端歌词面板整体滚动，取消歌词列表的零高度弹性限制；封面、歌曲信息、工具栏随内容滚动，收藏与歌单入口使用紧凑图标。
- 自动跟随按设备宽度选择正确滚动容器，手动滚动暂停跟随；桌面仍独立滚动歌词列表。保留在线歌词、译文、时间偏移和点击跳转。
- 无后端修改、新增依赖或数据库迁移。
- 验证：Node 回归与 Chromium 深浅主题 DOM 布局夹具通过；未执行完整 Vue/Vite 构建或真实 iOS Safari 联调。

# RESONANCE · v0.1.22

Commit: `fix(library): add FLAC action icons and album year fallback`

- 所有管理 FLAC 入口统一使用 FileAudio 图标。
- 专辑列表及详情显示年份：YEAR、DATE、ORIGINALDATE 优先，缺少有效年份时从最近的上级目录 `(YYYY)` 获取。不读取曲目文件名。
- 从现有索引计算显示年份，不修改原始标签、日期、专辑 ID 或数据库结构，无需重新扫描。

# RESONANCE · v0.1.21

Commit: `fix(ui): slim sidebar scrollbar and compact track filters`

- 全局导航使用与主内容区相同的轻量滚动条，支持深浅主题。
- 曲目及收藏页搜索、筛选、排序、结果操作合并为响应式工具栏，窄屏按组换行；保留全部操作。

# RESONANCE · v0.1.20

Commit: `fix(flac): simplify seektable preview`

- SEEKTABLE 仅显示 Seekpoint 总数及非零尾部字节数，不再展开原始 JSON；保留 Block 通用信息与管理功能。纯前端修改。

# RESONANCE · v0.1.19

Commit: `fix(flac): align artwork and anchor image menus to pointer`

- 桌面 Picture 区图片及简短说明与右侧表单共享高度；SHA-256 使用 MIME 旁的小图标悬浮查看。
- 图片操作菜单按点击坐标定位，支持右键，视口边缘自动调整。
- 恢复底部计算信息和结构验证文字按钮及保存状态图标。无后端修改。

# RESONANCE · v0.1.18

Commit: `fix(flac): simplify artwork metadata and format byte sizes`

- 移除重复的保存状态盾牌图标；保留结构验证入口。
- Picture 原图信息合并为轻量说明，图片 SHA-256 可展开；图片和编辑区顶部对齐，宽高及深度/色数分组。
- FLAC Manager 文件、图片、Block、计算信息及保存预览的大小统一采用 B / KB / MB / GB，悬停可查看精确字节；Padding 编辑和偏移仍使用原始数值。无后端修改。

# RESONANCE · v0.1.17

Commit: `fix(flac): refine empty states, headers and picture controls`

- 空状态使用独立 Empty 组件，无选中文件时隐藏保存栏；选择计数移到文件标题，文件和 Block 按钮略微降低高度，保留文字及位置。
- 当前 Block 标题合并文件名，计算及验证工具移至底部左侧，继续使用独立弹窗。
- 封面操作封装为图片点击组件，隐藏原生上传控件；原图只读信息放在图片下方，可编辑属性放右侧。无后端变更。

# RESONANCE · v0.1.16

Commit: `fix(flac): split desktop navigation and expand block editor`

- 桌面端文件列表与 Block 列表分别位于左上、左下，内部滚动；右侧完整编辑区独立滚动，底部保存栏固定。
- 根据实际工作区宽度切换布局，窄屏保留纵向布局并支持折叠文件列表。
- 保留输入框、草稿、拖拽、工具弹窗和 Mutagen 保存逻辑。

# RESONANCE · v0.1.15

Commit: `fix(flac): restore spacious block layout and separate file tools`

- FLAC Manager 恢复页面自然滚动，Block 列表和详情不再限制高度或内部滚动；所有块完整展示，左右面板对齐。
- Computed Information / Structure Validation 移至文件头部独立工具按钮，各自打开对话框，不影响当前选中 Block。
- STREAMINFO 使用可读字段名称及宽屏双列信息布局；原始 Payload Hash 放在详情尾部。标签输入框和全部保存逻辑不变。

# RESONANCE · v0.1.14

Commit: `feat(flac): organize metadata editing around blocks`

基于 v0.1.13。无新增依赖或数据库迁移。

- 取消四个平级 Tab，改为 Block 列表及下方详情；文件树、Block 列表、详情独立滚动，桌面统一固定工作区和保存栏。
- STREAMINFO 原始字段、Vorbis Comment 标签与 Vendor、Picture 与 Padding 分别归属对应 Block；计算信息和结构验证独立显示，目录封面入口移出。保留 Field Name / Value 输入框及标签撤销。
- 支持 Block 草稿插入、删除、拖拽重排及多个 Picture 的独立修改。批量结构一致才允许编辑，STREAMINFO 固定不改。新增支持 Picture、Padding、Vorbis Comment；Mutagen 始终合并 Padding 至末尾，删除全部 Padding 后写入零长度块，实际布局在预览明确显示。
- 保存仍由 Mutagen FLAC.save() 在临时副本执行；签名确认、校验及原子替换机制保持不变。读取、编辑、预览不写原始文件。

# RESONANCE · v0.1.13

Commit: `fix(flac): restore Mutagen saves and correct manager alignment and row drops`

基于 v0.1.12。无新增依赖或数据库迁移。

- 恢复 Mutagen FLAC.save()；仅确认保存后在临时副本上调用，原始二进制读取用于只读检查和保存校验。标签继续使用有序行、Picture 使用 Mutagen Picture、Padding 使用显式回调。
- 单个末尾 Padding 默认保持长度；Mutagen 会将多个或非末尾 Padding 归并到末尾，缺失 Padding 会生成零长度块，实际变化在预览的 padding_layout 中列出。非 Padding 未编辑 Payload 若不能保持，拒绝提交。
- 修复标签行拖拽上下半区插入，显示插入线；桌面文件列表与工作区面板上下对齐。
- 四个 Tab 暂时保留，后续 Block-centric 界面单独重构。

# RESONANCE · v0.1.12

Commit: `feat(flac): add isolated metadata manager with explicit verified saves`

基于 v0.1.10（v0.1.11 TLS 补丁作废）。无新增依赖或数据库迁移。

- FLAC Manager 懒加载路由；单曲、专辑、目录入口，标签/Block/技术信息/封面四个 Tab。
- 精确保留有序标签、大小写和重复行；结构一致的批量编辑保留各文件未编辑值。添加、删除、多行移动、排序、撤销、还原。
- 原始 Block 位置、长度、SHA-256、STREAMINFO、Vendor、Padding、原始 Picture 与目录封面、导入导出、手动完整性验证及原 mora 验证规则。
- 不按音源类别限制编辑；无自动保存。预览签名和快照检查后，显式 Save 才创建临时文件并验证原压缩音频帧、STREAMINFO 和实际 metadata。定向更新索引。
- 第一版不提供任意 Block 重排/删除、STREAMINFO 修改、M4A 编辑或批量归档。

# RESONANCE · v0.1.10

Commit: `fix(lyrics): expose upstream request errors and align HTTP headers`

基于 v0.1.9。无新增依赖、无数据库迁移。重启后端，刷新前端。

- 保留原 GET 接口、参数、歌词转换、文件保存及更新逻辑；补充 Accept、User-Agent、Referer，使用百分号编码搜索参数。
- 分别报告 HTTP 状态、TLS 证书、DNS、超时、其他网络错误、JSON 格式及 API 错误代码。后端日志不记录搜索词、响应正文或歌词。保持 TLS 证书校验。
- 当前环境无法解析 music.163.com，未验证远端实际请求；使用模拟响应测试诊断分支。

# RESONANCE · v0.1.9

Commit: `feat(lyrics): port manual online search, preview, save and update checks`

基于 v0.1.8。无新增 npm/Python 依赖、无数据库迁移。重启前后端；无需重新扫描。

- 使用用户提供的 Lyrics.zip 中 LyricsSearchView.swift、Utilities.swift 和 LyricsView.swift 的网易云接口、转换算法、文件命名及版本比较逻辑；保留原文/译文同文件、原始排序及空行过滤、两位小数时间戳、远端歌曲头和贡献者/song_id/version 标记。不自动搜索或检查更新。
- 歌词页在线搜索入口：当前查看曲目预填 ARTIST - TITLE、可修改关键词、显示前 30 个搜索结果及专辑/时长、点选预览完整 LRC、临时使用或保存。临时数据仅存在播放器 Pinia，切换曲目或刷新页面后释放。保存时以本地索引的首个 ARTIST 和 TITLE 命名，沿用 Swift 非法字符替换规则；只写配置的独立歌词目录，不写音频或自动改写 sidecar。已有同名文件需确认，文件指纹和目录变动检查，原子发布。保存后立即显示；后续曲目加载仍遵守现有歌词匹配优先级。
- 手动检测更新只针对当前配置匹配的本地 LRC，读取 song_id/version，远端原文 version 更大才提供新版本预览。沿用原 Swift 更新时传本地 artist/title 和字面量 album 的头部行为。不自动覆盖。
- 复用 UiDialog、UiCheckbox、Lucide、原生 CSS；使用 Python urllib，不增加网络依赖。在线访问由 Flask 服务器发起，可能受接口变动、地域、限流影响。

# RESONANCE · v0.1.8

Commit: `feat(streaming): add quality profiles, transcoding cache and live signal path`

基于 v0.1.7。新增 FFmpeg/FFprobe 可选系统运行依赖（Original 不需要）；无新增 npm/Python 依赖或数据库迁移。

- 曲目表固定列宽、长名称省略、操作图标同行，窄容器隐藏次要列；Teleport 浮层避免裁切。
- 七档规格上限、按需完整文件转码、缓存复用/失效、单工作线程、下一首预转码、设置中的容量/TTL/手动清理、浏览器独立音质偏好。原音频不写入。
- Signal Path 的 SOURCE 和 STREAM 独立读取实际规格及体积，Original 无 FFprobe 时使用索引；浏览器状态及设备名称仅展示可观测信息。
- 切换音质保留播放位置、暂停/播放意图和计数会话，异步旧请求不得替换当前音频。
- 冷缓存需要完整转码；正在运行的预转码不抢占；租约保护期间可临时超容量。iOS 的后台计时器/自动播放行为仍需真机验证。

---

# RESONANCE · v0.1.7

Commit: `fix(ui): reject duplicate playlist tracks, dismiss menus and soften search fields`

基于 v0.1.6。重启 Flask；Vite 热更新或刷新页面，无新增依赖，无需重扫或数据库迁移。

- 同一歌单按 track_id 拒绝重复添加，包括批量请求中的重复及并发重复请求；HTTP 409 / duplicate_playlist_track，弹窗保留并显示中文错误。批量冲突整批不写入；历史重复项不自动删除；不同歌单可包含同一首歌。
- 文件目录右键菜单与曲目更多菜单共享捕获阶段的外部点击及 Esc 关闭监听；曲目操作执行后关闭菜单，卸载时移除监听。
- 所有音乐库搜索框及顶部全局搜索采用更柔和的主题背景、边框和焦点样式，不修改通用设置输入框。
- 音频链路实测及转码仅作设计评估，本补丁没有引入 FFmpeg 依赖或改变播放流程。
- 验证：21 项 Python 核心测试通过，5 项 Flask API 测试因缺 Flask 跳过；7 项 Node 测试通过；22 个 Vue 模板编译、JS 语法检查通过；Chromium 深浅主题桌面/手机尺寸下验证实际 TrackTable 组件（模拟 store）菜单与搜索样式，文件目录使用实际关闭逻辑及 DOM 测试夹具。未执行完整 Vite 构建或真实 Safari 联调。

---

# RESONANCE · v0.1.6

Commit: `feat(collections): add playlist dialogs, favorites and play counts`

基于 v0.1.5。新增 SQLite favorites / play_events 表，启动时自动创建，保留已有音乐索引、歌单、密码和配置。重启 Flask 与 Vite；无需安装新依赖、重扫或删除数据库。

- 歌单首页调整网格与标题间距；创建、编辑、删除采用共享 UiDialog，选已有歌单或创建并添加采用 AddToPlaylistDialog。
- 专辑卡片、专辑详情、曲目表、封面播放页、歌词页、曲目信息页支持添加至歌单；心形按钮切换曲目收藏。
- 新增 /favorites 内置动态歌单；曲目列表及专辑详情支持仅收藏筛选，支持按播放次数降序。收藏/统计只存在 SQLite，与原始文件分离。
- 计数规则：通常实际累计播放 30 秒；时长不超过 30 秒的曲目达到 90%；暂停/缓冲/seek 不计入，单次播放会话最多计一次。单曲循环开启新会话。UUID 幂等写入；失败的网络请求在当前页面存活期间重试，尚未提供离线持久化队列，强制关闭页面可能丢失未确认记录。该规则参考 Apple Music for Artists 的 30 秒公开指标，但不是 Apple 私有个人历史算法。
- 新 API：GET /api/collection；PUT /api/favorites/<id>；POST /api/play-events；GET /api/tracks?favorite=1&sort=plays。仍使用现有认证机制。
- 验证：20 项 Python 测试通过，4 项 Flask API 测试因缺少 Flask 跳过；4 个 Node 听歌计数场景通过；22 个 Vue 模板编译、JS 语法检查通过；Chromium 双主题、1440/390 宽度下的真实 Dialog 与名称表单脚本（模拟保存操作）测试通过。未完成完整 Vite 构建或真实 Safari 音频事件联调。

---

# RESONANCE · v0.1.5

Commit: `fix(ui): stabilize folder tree and extract reusable settings controls`

基于 v0.1.4。无新增依赖、数据库迁移或配置格式变化。重启 Flask 与 Vite，不需要重新扫描（目录统计使用已有 SQLite 索引）。

- 目录树：同一目录、同一索引版本的请求由树与文件列表共享；索引刷新时保留已渲染数据，过期请求不得覆盖新数据；收起节点及隐藏目录树不再销毁子节点；无子目录不插入临时加载行。打开叶子节点后隐藏无效展开图标，保留缩进。失败可重试。
- 文件列表：目录、音频、附属文件与 `..` 统一行高。目录显示包含子目录的已索引可用音乐数量与总字节数；音频文件显示自身大小。统计来自 SQLite，不包含封面、LRC、未索引音频或其他附件，不实时递归读取磁盘。
- 曲目信息：规格标记和播放按钮共用对齐的操作行；小屏允许必要换行。
- 播放空状态：无曲目时使用单一中性面板，移除封面/歌词渐变和嵌套空状态边框，空状态居中，保留四页签外框。
- 设置：统一卡片、标题/说明、表单标签与控制列、按钮区间距，响应式适配。新增 components/ui/UiSelect.vue、UiCheckbox.vue、SettingsPanel.vue、SettingField.vue 与共享 ui.css。Select 使用 Vue、Teleport、原生 button、自定义 listbox；支持鼠标/触屏点击、键盘方向键、Home/End、Enter/Esc、点击外部关闭。替换歌词优先级、封面优先级及音乐库选择中的原生 select；Checkbox 仍保留原生输入语义并统一主题样式。
- 不涉及音源/封面识别规则、播放器引擎、认证、Vite 自定义端口或运行数据。

验证：16 项 Python 核心测试通过（3 项 Flask API 测试因环境缺少 Flask 跳过）；6 项 Node 测试通过；18 个 Vue 模板编译及 JS 语法检查通过。Chromium 使用实际 Vue 模板/CSS 和模拟状态验证双主题、四种窗口尺寸的播放外框、空状态、行高及目录滚动，使用组件脚本与模拟服务验证目录树延迟响应、收起/刷新以及 Select/Checkbox 的点击与键盘操作。尚未完成完整 Vite 构建、Flask API 联调或真实 macOS/iOS Safari 测试。
