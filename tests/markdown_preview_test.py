"""Markdown 分屏预览：渲染子集与编辑区/预览联动。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from _support import mkdtemp  # noqa: E402

import knowledge_os.config as config  # noqa: E402

tmp = Path(mkdtemp(prefix="knowledge_os-088-"))
config.APP_ROOT = tmp
config.DEFAULT_DATA_DIR = tmp / "data"

NOTE = """# 一级标题

正文 **加粗** 和 `代码` 以及 [链接](https://example.com) 与 [[双链|显示]]。

## 二级标题

- [x] 已完成项
- [ ] 待办项

1. 第一
2. 第二
   - 嵌套

> 引用一行

```python
print(1)
```

| 模块 | 状态 |
| --- | --- |
| 目录 | 完成 |

---
"""


def test_renderer() -> None:
    from knowledge_os.parsers.markdown_html import heading_anchor, to_html

    body = to_html(NOTE)
    assert '<a name="h1"></a><h1 style="font-size:' in body
    assert "</a><h1>一级标题</h1>" not in body  # 标题必须显式给字号
    assert "一级标题</h1>" in body and "二级标题</h2>" in body
    # 正文 12.5pt 时 h1 1.55 倍、h2 1.3 倍，都在可控范围内
    assert '<h1 style="font-size:19.4pt;">' in body
    assert '<h2 style="font-size:16.2pt;">' in body
    assert "<b>加粗</b>" in body
    assert "font-family:Consolas" in body
    assert 'href="https://example.com"' in body
    assert "显示" in body and "[[双链" not in body
    assert "bgcolor=" in body  # 代码块底色
    assert "<table" in body and "<th" in body
    assert "☑ 已完成项" in body and "☐ 待办项" in body
    assert "<li>☑" not in body  # 任务列表不再叠加圆点
    assert "<ul>" in body and "嵌套" in body
    assert "&lt;" not in body
    assert heading_anchor(3) == "h3"


def test_doc_fonts() -> None:
    """文档字号：编辑区 > 预览，且 macOS 的每个值都大于 Windows。"""
    from knowledge_os.design.tokens import DOC_PT, DOC_READ_PT, doc_font_points

    win_doc, win_read, win_code = doc_font_points("windows")
    mac_doc, mac_read, mac_code = doc_font_points("macos")
    # 需求是「原来太小」，两平台都得比旧值（12/11 与 13.9/12.8）大
    assert (win_doc, win_read) == (13.0, 12.5), (win_doc, win_read)
    assert (mac_doc, mac_read) == (15.0, 14.5), (mac_doc, mac_read)
    assert mac_doc > win_doc and mac_read > win_read
    assert mac_code > win_code
    # 等宽字体视觉偏瘦，编辑区字号不应小于预览
    assert win_doc >= win_read and mac_doc >= mac_read
    # 模块级常量跟着当前平台走
    assert DOC_PT == doc_font_points()[0]
    assert DOC_READ_PT == doc_font_points()[1]


def test_view_split(tmp: Path) -> None:
    from PySide6.QtWidgets import QApplication

    from knowledge_os.viewers.text import TextView

    app = QApplication.instance() or QApplication(sys.argv[:1])
    md = tmp / "预览.md"
    md.write_text(NOTE, encoding="utf-8")
    plain = tmp / "说明.txt"
    plain.write_text("纯文本", encoding="utf-8")

    view = TextView()
    view.resize(1100, 700)
    view.show()
    app.processEvents()
    assert view.open_path(md)[0]
    assert not view.preview_visible()

    assert view.toggle_preview() is True
    app.processEvents()
    assert view.preview_mode() == "split"
    assert view.preview_visible()
    sizes = view.split.sizes()
    assert abs(sizes[0] - sizes[1]) <= 40, sizes

    # 再点一次进全屏预览：编辑器让位，预览吃满，大纲不受影响
    assert view.toggle_preview() is True
    app.processEvents()
    assert view.preview_mode() == "full"
    assert view.editor.isHidden()
    assert view.preview_visible()
    full_sizes = view.split.sizes()
    assert full_sizes[0] == 0, full_sizes
    # 第三次回到编辑
    assert view.toggle_preview() is False
    app.processEvents()
    assert view.preview_mode() == "off"
    assert not view.editor.isHidden()
    assert not view.preview_visible()
    # 再来一轮，停在全屏，用 Esc 直接回编辑
    view.toggle_preview()
    view.toggle_preview()
    app.processEvents()
    assert view.preview_mode() == "full"
    from PySide6.QtCore import Qt as _Qt
    from PySide6.QtGui import QKeyEvent

    esc = QKeyEvent(QKeyEvent.KeyPress, _Qt.Key_Escape, _Qt.KeyboardModifier.NoModifier)
    view.eventFilter(view.preview, esc)
    app.processEvents()
    assert view.preview_mode() == "off"
    assert not view.editor.isHidden()
    # 回到分屏，后面接着验预览内容刷新
    view.toggle_preview()
    app.processEvents()
    assert view.preview_mode() == "split"
    # 字号真的落到控件上：编辑区等宽字号、预览默认字号各按 token 走
    from knowledge_os.design.tokens import DOC_PT, DOC_READ_PT

    assert view.editor.font().pointSizeF() == DOC_PT, view.editor.font().pointSizeF()
    assert view.preview.document().defaultFont().pointSizeF() == DOC_READ_PT
    assert "一级标题" in view.preview.toPlainText()
    assert view.preview.toPlainText().count("已完成项") == 1

    # 编辑区改了内容，预览跟着刷新
    view.editor.setPlainText("# 新标题\n\n新正文。\n")
    view._render_preview()
    app.processEvents()
    assert "新标题" in view.preview.toPlainText()

    # 只有 md 能开预览
    assert view.open_path(plain)[0]
    assert view.toggle_preview() is False

    assert view.open_path(md)[0]
    assert view.toggle_preview() is True
    app.processEvents()
    # 滚到文末，预览按最近的标题带过去（这里是 h2 之后的代码块区域）
    view.editor.verticalScrollBar().setValue(view.editor.verticalScrollBar().maximum())
    view._sync_preview()
    app.processEvents()
    assert view.preview.verticalScrollBar().value() >= 0
    view.close()


def test_nested_list_images(tmp: Path) -> None:
    """嵌套列表里的图片：曾经把缩进整数当目录传下去，`int / str` 直接崩。"""
    from knowledge_os.parsers.markdown_html import inline, to_html

    pic = tmp / "pic.png"
    pic.write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
        b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05"
        b"\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    text = (
        "# 图\n\n"
        "- 一级\n"
        "  - 二级 ![](pic.png)\n"
        "    - 三级 ![](pic.png)\n"
        "- 另一组\n"
        "  - 任务 ![图](pic.png)\n"
    )
    body = to_html(text, None, tmp, base_pt=12.5)  # 不许抛异常
    assert body.count("<img") == 3
    assert 'src="pic.png"' not in body, "相对图片必须换成本机绝对地址"
    assert body.count("file://") == 3 and "pic.png" in body
    # 三级嵌套结构还在
    assert body.count("<ul>") >= 2 and "三级" in body and "二级" in body

    # 防御：上游传错类型也不许炸（历史调用方可能把缩进整数传进来）
    assert "&lt;" not in inline("![](pic.png)", None, 0)  # type: ignore[arg-type]
    assert "pic.png" in inline("![](pic.png)", None, None)


def test_preview_keeps_place(tmp: Path) -> None:
    """长文档：进预览 / 进全屏都不能被甩到文末（曾经渲染未排完版就定位，滚到底）。"""
    long_md = tmp / "long.md"
    long_md.write_text(
        "\n\n".join(f"## 第 {i} 节\n\n" + "这是一段正文。" * 40 for i in range(1, 31)),
        encoding="utf-8",
    )

    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication

    from knowledge_os.viewers.text import TextView

    view = TextView()
    view.resize(1100, 700)
    view.show()
    app = QApplication.instance()
    for _ in range(2):
        app.processEvents()
    assert view.open_path(long_md)[0]
    app.processEvents()
    bar = view.editor.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    app.processEvents()
    top = view.editor.cursorForPosition(QPoint(0, 0)).blockNumber()
    assert top > 20, top

    view.toggle_preview()
    for _ in range(6):
        app.processEvents()
    pb = view.preview.verticalScrollBar()
    assert pb.maximum() > 0
    assert pb.value() < pb.maximum() * 0.8, (pb.value(), pb.maximum())
    assert pb.value() > 0
    # 分屏后编辑区变窄，同像素位置对应的行号会变，这里只要求还停在中段
    split_top = view._top_block()
    assert 0 < split_top < 100, split_top

    view.toggle_preview()
    for _ in range(6):
        app.processEvents()
    assert view.preview_mode() == "full"
    assert view._top_block() == split_top, "全屏时编辑器隐藏，仍应记住进全屏前的顶行"
    assert pb.value() < pb.maximum() * 0.8, (pb.value(), pb.maximum())

    from PySide6.QtCore import Qt as _Qt
    from PySide6.QtGui import QKeyEvent

    view.eventFilter(
        view.preview, QKeyEvent(QKeyEvent.KeyPress, _Qt.Key_Escape, _Qt.KeyboardModifier.NoModifier)
    )
    for _ in range(4):
        app.processEvents()
    assert view.preview_mode() == "off"
    assert bar.value() > 0, "退出全屏后编辑区不该回到顶部"
    view.close()


def main() -> None:
    test_renderer()
    test_doc_fonts()
    test_nested_list_images(tmp)
    test_view_split(tmp)
    test_preview_keeps_place(tmp)
    print("Markdown 预览测试通过", tmp)


if __name__ == "__main__":
    main()
