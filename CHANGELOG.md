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
