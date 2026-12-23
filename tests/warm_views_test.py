"""首帧后的空闲预热：把最近用过的格式视图提前建掉。

覆盖空闲预热的行为要点 T1–T5：
T1 关掉开关（warm_views = 0）时和改造前一样，只有文本视图；
T2 打开开关后按最近使用顺序预建，最多 warm_views 种；
T3 预热不碰当前文档（不切页、没有文件被打开）；
T4 预热过的格式再打开不重建视图，首开耗时压在 120ms 内；
T5 用户先动手打开文件，预热整体放弃。
"""

from __future__ import annotations

import os
import re
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from _support import mkdtemp  # noqa: E402

import knowledge_os.config as config  # noqa: E402

tmp = Path(mkdtemp(prefix="knowledge_os-168-"))
config.APP_ROOT = tmp
config.DEFAULT_DATA_DIR = tmp / "data"
KB = tmp / "KB"
KB.mkdir()
for i in range(3):
    (KB / f"笔记{i}.md").write_text(f"# 笔记 {i}\n\n正文 {i}\n", encoding="utf-8")


def set_warm(count: int) -> None:
    """把 config.toml 的 [ui] warm_views 改成 count，并丢掉解析缓存。"""
    cfg = config.config_path()
    text = cfg.read_text(encoding="utf-8") if cfg.exists() else ""
    line = f"warm_views = {count}"
    if re.search(r"^warm_views\s*=.*$", text, flags=re.MULTILINE):
        text = re.sub(r"^warm_views\s*=.*$", line, text, count=1, flags=re.MULTILINE)
    elif "[ui]" in text:
        text = text.replace("[ui]", f"[ui]\n{line}", 1)
    else:
        text = text.rstrip("\n") + f"\n\n[ui]\n{line}\n"
    cfg.write_text(text, encoding="utf-8")
    config.clear_cache()


def _write_png(path: Path) -> None:
    from PySide6.QtGui import QColor, QImage

    image = QImage(160, 100, QImage.Format_RGB32)
    image.fill(QColor("#3574F0"))
    image.save(str(path), "PNG")


_write_png(KB / "示意图.png")
(KB / "样例.py").write_text("print('hello')\n", encoding="utf-8")
config.save_knowledge_root(KB)

from _support import finish, pump, wait_until  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from knowledge_os.ui_qt import theme  # noqa: E402
from knowledge_os.ui_qt.knowledge.document import KnowledgeDocument  # noqa: E402
from knowledge_os.ui_qt.main_window import MainQtWindow  # noqa: E402

WARM_ORDER: list[str] = []
_REAL_WARM = KnowledgeDocument.warm_view


def record_warm(self, key: str) -> bool:
    built = _REAL_WARM(self, key)
    if built:
        WARM_ORDER.append(key)
    return built


def new_window(app) -> MainQtWindow:
    window = MainQtWindow(config.load())
    window.show()
    app.processEvents()
    return window


def close_window(app, window) -> None:
    window.close()
    window.deleteLater()
    pump(app, 0.2)


def main() -> None:
    app = QApplication(sys.argv[:1])
    theme.setup(app)

    image = KB / "示意图.png"
    code = KB / "样例.py"

    # T1：开关关掉，行为与改造前一致
    set_warm(0)
    w0 = new_window(app)
    kp0 = w0.knowledge_page
    kp0.state.touch_recent(image)
    kp0.state.touch_recent(code)
    pump(app, 1.6)
    assert set(kp0.document._views) == {"text"}, (
        f"warm_views=0 时不该预建别的视图，实际 {sorted(kp0.document._views)}"
    )
    close_window(app, w0)

    # T2：按最近使用顺序预建，最多 warm_views 种
    set_warm(2)
    KnowledgeDocument.warm_view = record_warm  # type: ignore[method-assign]
    w1 = new_window(app)
    kp = w1.knowledge_page
    doc = kp.document
    ok = wait_until(app, lambda: len(doc._views) >= 3, timeout=8.0)
    assert ok, f"预热没跑完，当前视图 {sorted(doc._views)}"
    assert WARM_ORDER == ["code", "image"], f"预热顺序应是最新用过的先建，实际 {WARM_ORDER}"
    assert set(doc._views) == {"text", "code", "image"}, sorted(doc._views)

    # T3：预热不碰当前文档
    assert doc.current_path is None, "预热不该打开任何文件"
    assert doc.current_view is None, "预热不该把视图切到前台"
    assert kp.stack.currentWidget() is kp.empty_page, "预热不该换掉空状态页"

    # T4：预热过的格式再打开不重建视图，首开够快
    image_view = doc.image_view
    t0 = time.perf_counter()
    doc.open_any(image)
    app.processEvents()
    cost = (time.perf_counter() - t0) * 1000
    assert doc.image_view is image_view, "预热过的图片视图被重建了"
    assert cost < 120, f"预热后首开图片 {cost:.0f}ms，超过 120ms"
    print(f"预热后首开图片 {cost:.0f}ms")
    close_window(app, w1)

    # T5：用户先动手，预热放弃
    set_warm(3)
    w2 = new_window(app)
    kp2 = w2.knowledge_page
    kp2.state.touch_recent(image)
    kp2.state.touch_recent(code)
    kp2.document.open_any(KB / "笔记0.md")
    pump(app, 2.0)
    assert set(kp2.document._views) == {"text"}, (
        f"用户已在看文件，不该继续预热，实际 {sorted(kp2.document._views)}"
    )
    close_window(app, w2)

    finish("warm_views_test: T1–T5 全过")


if __name__ == "__main__":
    main()
