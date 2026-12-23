# 参与开发

这个项目是**一个人维护的本地优先桌面应用**，欢迎 issue 与 PR，但请先读完下面几段，
能省掉来回一轮。

## 环境

```powershell
# Windows PowerShell，Python 3.10–3.13
python -m venv .venv
.venv\Scripts\pip install --no-deps -r requirements.lock
```

`--no-deps` 是必须的：这几个包在元数据里声明依赖 `PySide6` 元包，带上它会把 Addons、
Multimedia、WebEngine 一起装下来（约 240MB），本项目一个都用不到。

ruff 不进锁（锁是运行期依赖清单），单独装：`.venv\Scripts\pip install ruff`。

## 常用命令

```powershell
.venv\Scripts\python.exe run.py                          # 起界面
.venv\Scripts\python.exe tests\ci.py --jobs 1            # 全量回归（默认串行）
.venv\Scripts\python.exe tests\ci.py -k search           # 只跑文件名含 search 的
.venv\Scripts\ruff.exe check src tests run.py            # 静态检查
.venv\Scripts\python.exe scripts\check_arch.py           # 架构自检 + 最大文件 Top5
.venv\Scripts\python.exe -m PyInstaller knowledge_os.spec -y   # 打包到 dist/
```

界面测试全部跑在 `QT_QPA_PLATFORM=offscreen` 下，`tests/run_all.py` 会给每个脚本
一个独立的 `TEMP` 沙箱并在结束时删掉，跑完不该在 `%TEMP%` 留东西。

**并发说明**：`--jobs 2` 在本机出现过单个 Qt 进程挂死（单跑同一文件稳定通过），
所以默认串行；CI 也用串行。

## 代码约定

- **单文件 500 行上限**，超了就按职责拆 mixin 或子模块（`scripts/check_arch.py` 会拦）。
- **依赖单向**：`ui_qt` → `viewers` → `formats` → `parsers` / `services` → `config`。
  服务层与解析层不许 import Qt；viewers 不许 import `ui_qt`。
  `tests/test_architecture.py` 是这条规则的唯一执行者，改分层请连它一起改。
- 注释写"为什么"，不写"是什么"；踩过的坑写清触发条件，别只写结论。
- 新增格式：`parsers/` 放纯解析（不碰 Qt）→ `viewers/` 放视图 →
  `formats/handlers.py` 声明后缀与能力 → `formats/__init__.py` 里加一行实例。

## 提交

提交信息写**现象与结果**，不写"优化""调整"这类空话：

```
修主题切换后侧栏图标仍是旧色（apply_theme 未重取图标），切回浅色立即正确
启动耗时 4.1s → 2.3s：把 formats 的模块级视图导入改成 create_view 内就地导入
```

## PR

PR 描述按 `.github/PULL_REQUEST_TEMPLATE.md` 的四段写：现象 / 做法 / 验证 / 副作用。
"验证"一栏要写实际跑过的命令与数字，只有"本地测试通过"不算。

第一次跑 `pre-commit` 会做一次全仓格式化（`ruff format`），请把这次格式化单独提交，
不要和功能改动混在一起。
