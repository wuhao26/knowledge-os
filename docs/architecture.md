  架构说明

一份长期维护的结构约定，不是一次性重构计划。目标是把「变化原因不同」的代码分开，同时避免把一个单机应用拆成过度复杂的东西。

   依赖方向

```text
run.py
  └── app/            启动编排：窗口、单实例、提示
        ├── ui_qt/    窗口与页面
        │     ├── viewers/   各格式的 Qt 视图
        │     ├── formats/   格式能力声明与后缀注册表
        │     ├── services/  知识库用例、搜索、状态
        │     └── design/    设计 token 与原生控件小工具
        ├── formats/
        │     ├── parsers/   纯解析
        │     └── viewers/
        └── config.py        配置（包根，各层只读）
```

规则如下，`tests/test_architecture.py` 与 `scripts/check_arch.py` 都按这几条扫 AST：

| 层 | 职责 | 禁止 |
| --- | --- | --- |
| `config.py` | 读 `config.toml`、校验、给默认值；全应用唯一配置来源 | 依赖任何 UI 模块 |
| `parsers/` | 把文件字节变成结构化数据（office / eml / epub / markdown → html） | import Qt、services、viewers、formats |
| `services/` | 知识库用例：目录枚举、打开判定、搜索、状态持久化、链接索引 | import 任何 UI 或 viewer |
| `design/` | `tokens.py` 间距 / 圆角 / 语义色与深浅色判定；`widgets.py` 原生控件小工具（按钮、标签、图标、提示） | import 业务页面 |
| `viewers/` | 把解析结果画成 Qt 控件，只接收路径、解析结果与主题 token | import `formats`、知识库页面 |
| `formats/` | `handlers.py`：每个格式的 key / 后缀 / 能力位 / 视图构造；注册表 `handlers()` 是唯一分发入口 | 直接被页面绕过做后缀判断 |
| `syntax/` | 代码语言表与词法器（27 种语言、64 个后缀） | 依赖其他层 |
| `ui_qt/` | 窗口、知识库页、对话框；只调上面各层的公共出口 | 直接写磁盘（除页面自身的保存动作） |
| `app/` | `main.py`：建 QApplication、单实例、主题、窗口；`run.py` 只调 `main()` | 被下层 import |

`config.py` 故意留在包根没进 `app/`：`services`、`formats`、`ui_qt` 都要读它，搬进 `app/` 就变成「服务层依赖应用外壳」的反向依赖。

   启动路径

启动顺序是刻意排的，改动前先看这条链：

```text
run.py
 └── app/main.py          单实例锁 → 建 Config → MainQtWindow
       └── ui_qt/main_window.py
             ├── 系统标题栏 + 一条原生工具条（知识库入口 / 文件卡片 / 收藏·预览·大纲）
             ├── KnowledgePage   （构造即读根目录，文件树第一层）
             └── AboutPage
```

- **重模块只在用的时候 import**：`formats/handlers.py` 的 `create_view()` 里就地 import 各 viewer；`CodeHandler.extensions` 第一次真要匹配文件时才 import `syntax`；PDF / EPUB / Office 视图绝不在模块导入期加载。
- **首帧后再干活**：`warm_views` 在窗口显示后于空闲里预建最近用过的格式视图，数量由 `config.toml` 控制（0 关闭）。
- 首帧反馈 < 0.5 s、可交互 < 3 s 是准出线；打包版也要测，不只看源码运行。

   知识库页怎么拆

```text
ui_qt/knowledge/
├── page.py                KnowledgePage：三栏装配、根目录、状态编排、侧栏显隐
├── sidebar.py             KnowledgeSidebar：控件、手势、信号（不碰磁盘、不打开文档）
├── sidebar_build.py       TreeBuilder：分批建项、占位行、扁平列表
├── sidebar_expand.py      展开 / 收起手势与延迟加载
├── sidebar_deferred.py    延迟任务队列
├── sidebar_header.py      侧栏顶部：搜索框、视图切换
├── sidebar_reveal.py      定位到某个路径时的展开与滚动
├── sidebar_style.py       侧栏底色与分割线（走调色板，不写样式表）
├── document.py            KnowledgeDocument：文档头、脏标记、视图栈、保存与预览
├── document_open.py       打开 / 链接跳转 / 搜索定位 / 清空；失败重选
├── document_style.py      文档区底色与空状态排版
├── tree_actions.py        新建 / 重命名 / 删除 / 右键菜单
├── file_ops.py            改名同步、外部变化处理
├── watch.py               根目录、已加载目录与当前文件监听
├── flat.py                最近 / 收藏扁平列表
├── search_view.py         搜索结果页（分组、计数、空态）
├── search_worker.py       搜索线程与取消
└── dialogs.py             NameDialog
```

边界：`sidebar.py` 只发信号（`fileActivated`、`itemRenameRequested`、`contextMenuRequested`、`modeChanged`、`folderExpanded`），磁盘与打开动作全在页面；`document.py` 持有 `current_path`、脏标记、收藏状态与当前视图，打开流程在 `document_open.py`；`watch.py` 只发变化信号，自保存事件有忽略窗口避免「保存 → 外部变化 → 重载」抖动。

   格式与视图

新增一个格式的顺序固定为三步，不要跳：

1. `parsers/`：确需解析时写纯解析（不 import Qt）。
2. `viewers/`：写 `FormatView` 子类，只吃路径 / 解析结果 / 主题。
3. `formats/handlers.py`：声明 `key` / `name` / `extensions` / `caps`，实现 `create_view()`，并进注册表。

当前注册表 11 项，顺序固定：`text`、`code`、`image`、`pdf`、`epub`、`eml`、`docx`、`xlsx`、`odt`、`ods`、`odp`。

**边界守卫**：注册表之外的后缀先看「能不能当文本读」——`knowledge.looks_textual()` 要文件存在且确实读得出文本，才交给纯文本视图；二进制文件（zip、图片、可执行文件等）一律返回 `None`，右键「打开」随 `is_viewable()` 置灰，不会把二进制硬当文本铺屏。

   数据与状态

| 存什么 | 位置 | 谁写 |
| --- | --- | --- |
| 知识库正文 | 用户自己的文件夹，原文件 | `ui_qt/knowledge/document*.py`（原子写） |
| 最近 / 收藏 / 阅读位置 | `data/knowledge_ui.json` | `services/knowledge_state.py` |
| 搜索正文缓存 | `data/search_cache.json`（可关） | `services/search_disk_cache.py` |
| 用户配置 | `config.toml`（默认不存在） | 关于页 / 手写，`config.py` 只读 |

- 状态文件读失败一律当空，不弹窗；路径失效时清理对应记录。
- 正文搜索的缓存分两层：内存（文件数 / MB 上限）与落盘（可关、有 MB 上限），关掉应用后正文还在，下次首搜只做校验。
- 搜索有预算：`max_scan_mb`、`max_files`、`max_file_mb`，到线停下并提示「结果可能不完整」。

   设计与主题

- `design/tokens.py` 出间距、圆角、语义色，按平台（Windows 11 / macOS）给不同值；`design/widgets.py` 是公共原生控件层（文字按钮、提示标签、系统文件图标、toast）。
- 全应用**没有** QSS：控件外观由系统风格与 `QPalette` 决定，语义色只用在「画进内容里」的地方（代码高亮、Markdown 预览、图片 / PDF 底板）。
- `ui_qt/theme.py` 只做两件事：装系统字体与跟随系统深浅色。深浅色来源是 `QGuiApplication.styleHints().colorScheme()`，`app/main.py` 把 `colorSchemeChanged` 接到 `apply_theme_switch(window)`——它只重算内容渲染色，不重建文件树。
- 改配色的范围很窄：只动 `palette()` 与各视图的 `apply_theme()`；`tests/theme_switch_test.py` 覆盖「换色不重建树、不重开文档、内容色被重算」。

   打包与资源

- `knowledge_os.spec`：onedir，产物 `dist/knowledge_os/`，`assets/` 随包，排除 WebEngine / Qt3D / Multimedia / Quick。
- 图标与启动卡片读 `assets/app.png`，exe 图标用 `assets/app.ico`；`ui_qt/assets.py` 是唯一定位入口（冻结态取 `sys._MEIPASS/assets`，开发态取仓库 `assets/`）。
- 冻结态 `APP_ROOT` 是 exe 所在目录，`config.toml` 与 `data/` 跟着 exe 走——是绿色版，不是安装版。新增任何「相对程序根」的路径都必须经 `APP_ROOT`，否则会写进 `_internal`。

   验证

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe scripts\check_arch.py                   分层 + 500 行 + 黑名单
.\.venv\Scripts\python.exe tests\ci.py --jobs 1                    全量 16 个用例
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1
```

通过标准：被禁止的上层依赖不出现；已知删除的模块（见 `tests/test_architecture.py` 的 `REMOVED`）不再被 import；单文件不越过基线。

   不做的事

- 不引入 ORM、DI 容器、消息总线、微服务。
- 不为每个类单独建文件；`utils.py` / `helpers.py` 只在至少两处真实共享时才允许存在。
- 不抽象「通用按钮 / 通用页面」，共享只到数据层与 token。
- 不在一次提交里全量搬家，每个模块单独拆、单独跑测试。
- 不为移动端提前抽象存储层；等形态确定再在 `services` 外面加 `Storage` 协议。
