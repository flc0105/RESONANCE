# RESONANCE · v0.1.4

Commit: `fix(library): use native source tags and configurable artwork; refine folder and lyrics layout`

基于 v0.1.3。无新增依赖，保留 Vite 配置、lockfile、.env 和 data/。停止服务后应用补丁，启动后在设置 → 音乐库索引中执行一次增量扫描；如需更改封面优先级，可在设置 → 专辑封面选择并保存并更新封面。

- `backend/sources.py`：注册式平台适配器，优先按原始标签识别 mora、OTOTOY、Qobuz；不读取自定义 SOURCE/SOURCE_URL，不从普通备注中猜测平台；未识别时仅匹配所在目录的 `[平台]`，最近父目录优先。保留 Apple Music、YouTube、Bilibili 目录 fallback。未知仍为 Unknown，Qobuz 沿用现有显示名。
- `backend/artwork.py`：默认 cover.jpg 等同目录文件优先，失败后尝试内嵌图片；可反转优先级，损坏或过大的图片自动跳过。缩略图仍独立保存于 data/artwork。相同目录图片在一次扫描中复用处理结果。Mutagen 仍需读取 FLAC metadata blocks；外部封面优先不意味着完全跳过内嵌图读取。
- SQLite 启动时自动为 tracks 新增 index_stamp 字段；首次增量扫描会重新索引旧记录。封面优先级、同目录图片文件签名（大小/时间/ inode）或规则版本变化时可自动重索引，不必修改原始文件时间戳。保留曲目 ID、歌单、登录凭据。音源变化可能导致专辑重新分组；旧的专辑 ID 链接可能变化。旧缩略图保留，不做自动清理。
- 文件目录：固定标题及路径栏，文件列表和目录树独立滚动，桌面两侧等高，手机仍纵向布局；保留可关闭树和 .. 导航。
- 歌词：左侧封面在自身列中居中，译文开关与时间偏移控件右边缘对齐，去掉重复进度条；保留全局播放器进度和四页签共用外框。

验证：15 项 Python 测试通过（3 项 Flask API 测试因环境缺少 Flask 跳过）；14 个 Vue 模板编译、JS/Python 3.10 语法检查通过。Chromium 使用实际模板/CSS 和模拟状态验证 1695×855、1280×720、1024×768、390×844 两种主题的边界、目录滚动及控件对齐；尚未进行完整 Vite 构建或真实 Safari 联调。
