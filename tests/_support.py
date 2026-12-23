"""测试共用的等待工具：等异步刷新落定，别只 processEvents 一次就当完事。

界面里有些事情是排队做的：文件系统 watcher 的抖动合并、侧栏懒加载子目录、
「最近文档」防抖计时器（400ms）、外部改动后的整树重载。串行跑时这些事件通常
在下一行代码前就喷完了；并行跑（几个 Qt 进程抢同一批核）时会晚几十上百毫秒，
于是「断言的时刻」比「刷新的时刻」早一点，测试随机红。

这些函数把这些等待显式化：等到条件成立、或等到某个值连续若干秒不再变化。
"""

from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, TypeVar

T = TypeVar("T")

# 本轮建的临时目录：正常退出、finish() 退出、异常退出都要收干净
_TEMPS: list[Path] = []


def mkdtemp(prefix: str = "knowledge_os-") -> Path:
    """建一个用完就删的临时目录。

    脚本里别直接 `tempfile.mkdtemp`：那个没人收，一轮全量跑完会在 %TEMP% 里留下
    几十份知识库副本，跑几天就是上千个目录。
    """
    # resolve() 不是多余的：CI 上 %TEMP% 可能是 junction 或 8.3 短名，
    # 目录树、状态文件里的路径会被规范化成另一种写法，随后 relative_to 与等值比较全落空
    path = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    _TEMPS.append(path)
    return path


def cleanup() -> None:
    """删掉本轮建的所有临时目录（幂等）。"""
    while _TEMPS:
        shutil.rmtree(_TEMPS.pop(), ignore_errors=True)


atexit.register(cleanup)


def finish(message: str) -> None:
    """打印结论并立即退出，跳过解释器退出时的 Qt 全局析构。

    offscreen 平台上 Qt 静态析构偶发 0xC0000005（退出码 3221225477），
    并行时更容易撞上；走到这里断言已经全过、也没有待落盘的状态，
    所以直接退比让进程带着 Qt 对象去析构更可靠。退出前先收临时目录：
    `os._exit` 不会触发 atexit。
    """
    cleanup()
    print(message)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)


def pump(app, seconds: float = 0.1) -> None:
    """空转一段时间，期间持续处理事件。"""
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        app.processEvents()
        time.sleep(0.005)


def wait_until(app, cond: Callable[[], bool], timeout: float = 15.0) -> bool:
    """等 cond() 为真，超时返回最后一次的取值。"""
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        if cond():
            return True
        app.processEvents()
        time.sleep(0.01)
    return bool(cond())


def wait_stable(app, value: Callable[[], T], quiet: float = 0.4, timeout: float = 15.0) -> T:
    """等 value() 连续 quiet 秒不再变化，返回最后的取值。"""
    deadline = time.perf_counter() + timeout
    last = value()
    stable_since = time.perf_counter()
    while time.perf_counter() < deadline:
        app.processEvents()
        time.sleep(0.01)
        now = value()
        if now != last:
            last = now
            stable_since = time.perf_counter()
        elif time.perf_counter() - stable_since >= quiet:
            break
    return last


def check_font_stack() -> None:
    """字体栈跟着平台走：界面用系统字体栈，不是写死 Segoe UI（macOS 上会触发别名解析，090 回归）。

    旧实现里字体挂在皮肤库的全局配置里；改用原生控件后由 `theme.setup()`
    直接写进 QApplication 的字体，这里换成验那个。四个界面脚本都要在
    `theme.setup()` 之后验一遍，放在这里免得各抄一份。
    """
    from PySide6.QtWidgets import QApplication

    from knowledge_os.design.tokens import UI_FONT_FAMILIES

    app = QApplication.instance()
    assert app is not None, "调用方要先建好 QApplication"
    assert list(app.font().families()) == list(UI_FONT_FAMILIES)


def ui_kb(tmp: Path) -> Path:
    """造一份界面测试用的知识库（md / txt / eml / py / png），返回根目录。

    Qt 界面相关的几个脚本共用这一份夹具：内容一旦统一，断言里的具体文字
    （「原子笔记」「周报邮件」「7 个主题」）才不会各写各的。
    """
    import knowledge_os.config as config

    KB = tmp / "kb"
    (KB / "项目").mkdir(parents=True)
    (KB / "项目" / "知识管理.md").write_text(
        "# 知识管理：从收件箱到常青笔记\n\n"
        "把上周的会议纪要拆成**原子笔记**，再挂到 `项目/知识库` 下。\n\n"
        "- 收件箱清空\n- 补 [[双向链接]]\n\n"
        "![结构示意](../示意图.png)\n",
        encoding="utf-8",
    )
    (KB / "读书笔记.md").write_text(
        "# 卡片笔记写作法\n\n> 不要先想结构，先写卡片。\n\nZettelkasten 的四个原则……\n",
        encoding="utf-8",
    )
    (KB / "想法碎片.txt").write_text("临时想法：给搜索页加一个「本周」筛选。", encoding="utf-8")
    (KB / "项目" / "邮件示例.eml").write_bytes(
        (
            "From: A <a@example.com>\r\nTo: B <b@example.com>\r\n"
            "Subject: =?utf-8?b?5ZGo5oql6YKu5Lu2?=\r\n"
            "Date: Fri, 28 Nov 2026 10:30:00 +0800\r\n"
            "MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
            "邮件正文示例。\r\n"
        ).encode("utf-8")
    )
    (KB / "样例.py").write_text(
        "import os\n\n\nclass Demo:\n"
        '    """代码视图示例。"""\n\n'
        "    def run(self):\n"
        "        # 行号与高亮\n"
        '        print("hello", 42)\n',
        encoding="utf-8",
    )
    # 160×100 示意图，供 Markdown 图片排版与预览加载
    from PySide6.QtGui import QColor, QImage

    image = QImage(160, 100, QImage.Format_RGB32)
    image.fill(QColor("#3574F0"))
    image.save(str(KB / "示意图.png"), "PNG")
    config.save_knowledge_root(KB)
    return KB


def tree_dump(sidebar) -> list[tuple[str, int]]:
    """把侧栏顶层节点摘出来，用于失败时说明「树里到底有什么」。"""
    tree = sidebar.tree
    return [
        (tree.topLevelItem(i).text(0), tree.topLevelItem(i).childCount())
        for i in range(tree.topLevelItemCount())
    ]
