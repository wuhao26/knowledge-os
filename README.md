# knowledge_os · 个人知识库

一个**纯本地、离线、绿色版**的桌面知识库：直接读你磁盘上的文件夹，不建库、不导入、不上传。Markdown 源码编辑 + 实时渲染预览，常见办公与阅读格式直接预览，全文搜索在本地跑完。

- 一个知识库 = 你选中的一个文件夹，文件就是唯一数据源，删掉软件文件还在。
- 没有账号、没有后端、没有云同步：程序在任何时候都不会联网。
- 界面只用 Qt 自带控件与系统调色板：Windows 上是 Windows 11 的窗口框架，macOS 上是原生标题栏，深浅色都跟随系统。

> 本项目由作者早前的个人知识库程序裁剪而来，只保留知识库主线，按公开项目的规范重新组织。

> **AI 辅助开发声明**
>
> 本项目在 AI 工具（大语言模型）辅助下开发，代码、测试、文档与文案含人机协作成分，**部分代码未经逐行人工审查**，也可能未在全部平台与边界场景验证。请在使用前自行阅读并评估；发现缺陷、行为不符或安全问题欢迎提 issue（安全类见 [SECURITY.md](SECURITY.md)）。重要数据请自行保留备份，不要把它当作唯一副本。

## 功能

### 知识库与浏览

| 能力 | 说明 |
| --- | --- |
| 文件夹即知识库 | 任选一个本地目录当根，侧栏是真实文件树，不改动目录结构、不写隐藏索引 |
| 三种侧栏视图 | 文件树 / 最近打开 / 收藏，切换即用，选中态跟着文档走 |
| 懒加载目录 | 大目录分批建项，展开时才读子目录，十万文件也不会卡住首屏 |
| 目录操作 | 新建文件与文件夹、内联改名、删除走系统回收站、右键菜单 |
| 外部变化跟随 | 根目录与当前文件被外部改动时自动刷新，自保存事件有忽略窗口避免抖动 |
| 阅读位置记忆 | 最近、收藏与上次读到的位置按根目录分别记录，换机器不串 |

### 阅读与编辑

| 格式 | 能力 |
| --- | --- |
| Markdown（`.md`） | 源码编辑 + 右侧实时渲染预览（250 ms 防抖）：标题 / 引用 / 列表 / 表格 / 代码块 / 图片按排版渲染；行内 `[[目标]]` 可点跳转；大纲、查找替换、粘贴图片、`- [ ]` 复选框、1.2 s 自动保存 + `Ctrl+S` |
| 纯文本（`.txt` 等） | 直接编辑保存，保留原换行符 |
| 代码（27 种语言 / 64 个后缀） | 只读高亮 + 可切换源码编辑，浅色 / 深色两套配色，按语言分色 |
| 图片（PNG / JPG / WebP / GIF / SVG…） | 缩放、适应窗口，大图按视口解码 |
| PDF | 内嵌阅读，翻页与缩放 |
| EPUB | 章节列表 + 正文排版 |
| 邮件（`.eml`） | 按 Outlook 阅读窗格排布：头部信息、正文、附件清单 |
| Word / Excel / ODT / ODS / ODP | 只读解析成富文本与表格，不依赖 Office 安装 |

不认识的格式不会硬当文本铺屏：注册表里没有后缀就明确提示不支持。

### 搜索

- 侧栏搜索常驻，命中结果按「文件名 / 正文」分组排序，点一条直接定位到文件和所在目录。
- 默认后台线程跑，可随时取消；扫描有预算（正文字数、文件数、单文件大小），到线停下并提示「结果可能不完整」。
- 内存缓存 + 可选正文落盘缓存：关掉应用后正文还在，下次首搜只做校验。

### 界面

- 单窗口三栏：侧栏（搜索 + 文件树）、文档区、右栏（大纲 / 附件等，按视图出现）。
- 用系统标题栏（Windows 上是系统绘制的那条，macOS 上是红绿灯那条），下面一条工具条：左边「知识库」入口（点它切换侧栏显隐，键盘 `Ctrl+Shift+B`），右侧是当前文件的卡片与收藏 / 预览 / 大纲。
- 不写自定义样式表、不做皮肤：按钮、滚动条、菜单、对话框都是系统样子，深浅色跟随系统设置，换色时只重算内容渲染色，不重建文件树。

## 明确不做的事

写在这里是为了别在 issue 里反复确认：

- **不含云同步、账号、协作**：数据只在你自己的磁盘上。
- **不含移动端**：只有桌面端。
- **不用数据库**：文件是唯一数据源，界面状态与搜索缓存都是 `data/` 下的 JSON。

## 安装与运行

**本仓库只发源码，不提供预编译安装包**：Release 的附件只有 GitHub 自动生成的源码包，没有 exe。下面是从源码跑起来的完整步骤。

需要 Python **3.10+**（PySide6 6.12 的下限，不是我们挑的）。

```powershell
cd <仓库目录>
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
# macOS / Linux：.venv/bin/python -m pip install -r requirements.lock
.\.venv\Scripts\python.exe run.py
```

`requirements.lock` 是锁定版本（可复现），`requirements.txt` 是可读的范围声明，两者同源。依赖只有四个包：`PySide6-Essentials`、`PySide6-Pdf`、`Send2Trash`、`shiboken6`（Python < 3.11 再加 `tomli`）。不要改写成 `PySide6` 元包——它会连带拉进 Addons、Multimedia、WebEngine（约 240 MB），本项目一样都用不到。

一键脚本（Windows）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\dev_setup.ps1   # 建 venv、装依赖、装开发工具、装 pre-commit
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\test.ps1        # ruff + 架构自检 + 全量测试
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1       # PyInstaller 打包
```

## 配置

程序**默认不生成** `config.toml`，缺项一律走内置默认值。想改：把 `config.example.toml` 复制成 `config.toml`，或在「关于」页里直接编辑（写回同一份文件）。主要项：

| 段 | 关键项 | 作用 |
| --- | --- | --- |
| `[knowledge]` | `root` | 知识库根目录，界面里选也会写回这里 |
| `[ui]` | `window_title` | 窗口标题（界面字体跟随系统，不做配置项） |
| `[ui]` | `warm_views` | 首帧后在空闲里预建最近用过的格式视图，最多几种（0 关闭） |
| `[search]` | `async`、`max_scan_mb`、`max_files`、`max_file_mb` | 后台搜索与扫描预算 |
| `[search]` | `cache_files`、`cache_mb`、`disk_cache`、`disk_cache_mb` | 内存缓存与正文落盘缓存 |
| `[storage]` | `data_dir` | 界面状态与搜索缓存的落盘目录 |

`config.toml` 与 `data/` 在 `.gitignore` 里，含个人路径的东西不要提交。

## 数据与隐私

- 知识库正文：你自己文件夹里的原文件，程序只做原子写入（临时文件 + 替换），失败回滚旧内容。
- 界面状态：`data/knowledge_ui.json`（最近、收藏、阅读位置等），删掉只丢这些记录。
- 不联网：没有遥测、没有自动更新、没有远程请求。唯一的网络行为是你自己执行 `pip install`。
- 环境变量 `KNOWLEDGE_OS_CONFIG` 可把配置指到别处（测试与多实例用）。

## 目录结构

```text
knowledge_os/
├── run.py                  # 入口：只启动 Qt
├── src/knowledge_os/       # 应用包
│   ├── app/                # 启动编排（窗口、单实例、提示）
│   ├── config.py           # 配置读取与校验（单一来源）
│   ├── design/             # 设计 token（色板 / 间距 / 字体）与原生控件小工具
│   ├── formats/            # 格式能力声明与后缀注册表
│   ├── parsers/            # 纯解析，不 import Qt
│   ├── services/           # 知识库用例、搜索、状态、链接索引
│   ├── syntax/             # 代码词法器与语言表
│   ├── ui_qt/              # 窗口、知识库页、对话框
│   └── viewers/            # 各格式的 Qt 视图
├── tests/                  # 全量回归（每个用例独立进程）
├── docs/                   # 使用说明、架构、开发与发布文档
├── assets/                 # 应用图标
├── licenses/               # 第三方许可证正文（LGPL-3.0 / BSD-3 / MIT / GPL-2.0+例外）
└── scripts/                # 开发 / 测试 / 打包脚本
```

分层与依赖方向见 [docs/architecture.md](docs/architecture.md)，由 `tests/test_architecture.py` 与 `scripts/check_arch.py` 机械检查：底层不许反向 import 上层，单文件不超过 500 行。

## 开发

```powershell
# 全量测试（每个用例独立进程，失败自动重跑一次以区分抖动）
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe tests\ci.py --jobs 1

# 只跑架构守卫
.\.venv\Scripts\python.exe scripts\check_arch.py

# 静态检查
.\.venv\Scripts\ruff.exe check src tests scripts
```

测试请**串行**跑（`--jobs 1`）：并行下界面冒烟用例在本机会偶发挂死，与代码无关。细节见 [docs/dev/测试.md](docs/dev/测试.md)。

打包后可以用自检确认各格式视图都进了 exe：

```powershell
.\dist\knowledge_os\knowledge_os.exe --self-test --dir="<样例目录>"
```


## 参与贡献

- 提交前读 [CONTRIBUTING.md](CONTRIBUTING.md)：需求先方案、验收条目一次说全、提交信息写现象与结果。
- 安全问题按 [SECURITY.md](SECURITY.md) 走私密渠道，不要开公开 issue。
- 交流与行为准则见 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。

## 许可证

[MIT](LICENSE)。第三方依赖的版本、许可证与义务（Qt 以 LGPL 动态链接使用）逐条列在 [NOTICE](NOTICE)，各许可证正文在 [`licenses/`](licenses/)；二进制产物里会一并带上这三份内容。

## 沿革

本项目是作者个人知识库程序的公开裁剪版：只保留知识库主线，按公开项目的规范重新组织，版本号从 `0.1.0` 起。逐条变更见 [CHANGELOG](CHANGELOG.md)。
