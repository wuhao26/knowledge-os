"""Qt 版入口：装字体、进入事件循环。

导入顺序是刻意排的：`main_window` 会把整棵页面树一起拉进来（近一秒），这段时间
屏幕上什么都不显示，点快捷方式像是没反应。所以先建 QApplication、先显示启动卡片，
再去 import 重的东西。
"""

from __future__ import annotations

import sys

FADE_MS = 220


def apply_theme_switch(window) -> None:
    """系统深浅色变了之后要做的事：重算内容色，不重建文件树。

    主题只改颜色，但老的实现会调 `knowledge_page._load_root()`：清树、重列目录、
    逐个恢复展开，还会把当前文档关掉重开（3060 节点实测 1.4s，全流程 4.7s）。
    现在原生控件由系统自己重绘，我们只把「照着色板画进内容里」的东西重算一遍
    （`theme.refresh` 逐个顶层窗口调 `apply_theme`），树与展开状态都不动。

    例外：知识库根目录已被删除（拔盘、手删），侧栏会停在死目录上，这时才整页重来。
    """
    from ..ui_qt import theme

    theme.refresh()
    page = window.knowledge_page
    if page.root is None or not page.root.exists():
        page._load_root()


def _arg(argv: list[str], name: str, default: str = "") -> str:
    """取 `--name=value` 形式的参数值。"""
    prefix = f"--{name}="
    for item in argv:
        if item.startswith(prefix):
            return item[len(prefix) :]
    return default


def _self_test(argv: list[str]) -> int:
    """冻结版自检：把 `--dir` 里的文件逐个打开，报告落到哪个视图。

        knowledge_os.exe --self-test --dir="<样例目录>" [--log=<日志文件>]

    冻结后没有控制台，视图没被打进去只会表现为「点了没反应」，所以用这条命令
    把每个样例文件真的交给 handler 打开一遍。结论同时写日志（默认 exe 旁的
    `selftest.log`），最后一行固定是 `自检 N 个文件，失败 M`。配置与数据目录
    指向临时目录，不动用户数据。
    """
    import os
    import tempfile
    from pathlib import Path

    sample_dir = _arg(argv, "dir", "")
    if not sample_dir:
        print("用法：--self-test --dir=<样例目录> [--log=<日志>]")
        return 2
    root = Path(sample_dir)
    if not root.is_dir():
        print(f"样例目录不存在：{root}")
        return 2

    from .. import config

    program_dir = Path(sys.executable).parent
    log_path = Path(_arg(argv, "log", "") or (program_dir / "selftest.log"))

    scratch = Path(tempfile.mkdtemp(prefix="knowledge_os-selftest-"))
    config.APP_ROOT = scratch
    config.DEFAULT_DATA_DIR = scratch / "data"
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])

    from ..formats import handler_for
    from ..ui_qt import theme

    theme.setup(app)
    app.processEvents()

    lines: list[str] = [f"样例目录：{root}"]
    failures = 0
    files = sorted(p for p in root.rglob("*") if p.is_file())
    for path in files:
        handler = handler_for(path)
        if handler is None:
            failures += 1
            lines.append(f"[失败] {path.name}: 没有对应的 handler")
            continue
        try:
            view = handler.create_view()
            if view is None:
                failures += 1
                lines.append(f"[失败] {path.name}: {handler.key} 没给出视图")
                continue
            ok, reason = view.open_path(path)
        except Exception as exc:
            failures += 1
            lines.append(f"[失败] {path.name}: {type(exc).__name__}: {exc}")
            continue
        if ok:
            lines.append(f"[通过] {path.name} → {type(view).__name__}")
        else:
            failures += 1
            lines.append(f"[失败] {path.name} → {type(view).__name__}: {reason}")
    lines.append(f"自检 {len(files)} 个文件，失败 {failures}")

    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        lines.append(f"日志：{log_path}")
    except Exception as exc:
        lines.append(f"日志写入失败：{type(exc).__name__}: {exc}")

    for line in lines:
        print(line)
    return 0 if failures == 0 else 1


def main() -> None:

    # 冻结版自检：python run.py --self-test --dir=<样例目录>
    if "--self-test" in sys.argv:
        sys.exit(_self_test(sys.argv))

    # 打包后任务栏会把窗口归到 python.exe 名下，显式给个 AppUserModelID 才用自己的图标
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "isui.knowledge_os.desktop"
            )
        except Exception:
            pass

    from PySide6.QtCore import QEasingCurve, QPropertyAnimation
    from PySide6.QtWidgets import QApplication

    from ..ui_qt.splash import StartupSplash

    app = QApplication(sys.argv)
    app.setApplicationName("knowledge_os")
    app.setApplicationDisplayName("个人知识库")

    # 卡片只依赖 QtWidgets，import 下来约几十毫秒，屏幕立刻有反馈
    splash = StartupSplash()
    splash.show()
    app.processEvents()

    from ..config import load
    from ..ui_qt import theme
    from ..ui_qt.main_window import MainQtWindow

    theme.setup(app)

    window = MainQtWindow(load())

    def on_theme_changed(*_args) -> None:
        apply_theme_switch(window)

    # 深浅色只跟随系统：Qt 6.5 起 colorSchemeChanged 就是系统设置的变更通知
    hints = app.styleHints()
    if hasattr(hints, "colorSchemeChanged"):
        hints.colorSchemeChanged.connect(on_theme_changed)

    # 窗口露面后 Qt 还要跑一轮布局与首次绘制，那两百毫秒里露出的是一块白底
    # （看起来像"闪一下"）。先以全透明显示，等首帧画好再淡入，白底就看不见了。
    window.setWindowOpacity(0.0)
    window.show()
    splash.close()

    fade = QPropertyAnimation(window, b"windowOpacity", window)
    fade.setDuration(FADE_MS)
    fade.setStartValue(0.0)
    fade.setEndValue(1.0)
    fade.setEasingCurve(QEasingCurve.OutCubic)
    fade.finished.connect(lambda: window.setWindowOpacity(1.0))
    fade.start()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
