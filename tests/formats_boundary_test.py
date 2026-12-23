"""边界行为：注册表之外的后缀怎么处理，以及不认识的配置段不能拖垮启动。

三条守护：
B1 格式注册表内容稳定，每个 handler 的后缀清单不重复、不含未知项；
B2 未登记的后缀只有「确实存在且读得出文本」才走纯文本兜底，二进制文件判为不支持；
B3 config.toml 里出现本程序不认识的段与键时，启动照常、默认值照常，写回不破坏原文。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from _support import finish, mkdtemp  # noqa: E402

tmp = Path(mkdtemp(prefix="knowledge_os-boundary-"))

import knowledge_os.config as config  # noqa: E402

config.APP_ROOT = tmp
config.DEFAULT_DATA_DIR = tmp / "data"

from knowledge_os.formats import handler_for, handlers, is_viewable  # noqa: E402

# ---------- B1 注册表 ----------
EXPECTED = ["text", "code", "image", "pdf", "epub", "eml", "docx", "xlsx", "odt", "ods", "odp"]
keys = [h.key for h in handlers()]
assert keys == EXPECTED, f"handler 清单不对：{keys}"

by_key = {h.key: h for h in handlers()}
text_exts = set(by_key["text"].extensions)
code_exts = set(by_key["code"].extensions)
# 后缀必须是单个点开头的干净形式（曾出现过 ".svg.txt" 这种笔误）
for ext in text_exts | code_exts:
    assert ext.startswith(".") and ext.count(".") == 1, f"后缀写法不对：{ext}"
# 代码文件先按文本登记，再由 code handler 覆盖成高亮；
# 顺序在 formats/__init__.py 的 _HANDLERS 里，code 必须排在 text 之后。
assert code_exts, "代码后缀不能为空"
assert keys.index("code") > keys.index("text"), "code handler 必须排在 text 之后才会覆盖"
for ext in code_exts:
    assert handler_for("x" + ext) is by_key["code"], f"{ext} 应解析到 code"
for ext in text_exts - code_exts:
    assert handler_for("x" + ext) is by_key["text"], f"{ext} 应解析到 text"

# ---------- B2 未登记后缀的兜底 ----------
KB = tmp / "KB"
KB.mkdir()
readme = KB / "说明.md"
readme.write_text("# 说明\n", encoding="utf-8")
unknown_text = KB / "笔记.weird"
unknown_text.write_text("纯文本内容\n", encoding="utf-8")
unknown_bin = KB / "资料.blob"
unknown_bin.write_bytes(b"PK\x03\x04" + bytes(range(256)) * 4)  # 二进制：读不出文本
no_suffix = KB / "README"
no_suffix.write_text("没有后缀的纯文本\n", encoding="utf-8")
missing = KB / "不存在.weird"

assert handler_for(readme) is not None and handler_for(readme).key == "text"
assert handler_for(unknown_text) is not None, "未知后缀只要读得出文本仍走纯文本兜底"
assert handler_for(unknown_text).key == "text"
assert handler_for(no_suffix) is not None and handler_for(no_suffix).key == "text"
assert handler_for(unknown_bin) is None, "二进制文件不该被当文本铺屏"
assert not is_viewable(unknown_bin), "is_viewable 应为 False"
assert handler_for(missing) is None, "不存在的路径按不支持处理"

# UI 侧：打开二进制文件不切视图、当前文档保持为空
from PySide6.QtWidgets import QApplication  # noqa: E402

from knowledge_os.ui_qt import theme  # noqa: E402
from knowledge_os.ui_qt.main_window import MainQtWindow  # noqa: E402

config.save_knowledge_root(KB)
app = QApplication(sys.argv[:1])
theme.setup(app)
window = MainQtWindow(config.load())
window.show()
app.processEvents()
kp = window.knowledge_page
kp.open_file(unknown_bin)
app.processEvents()
assert kp.document.current_path is None, "打开二进制文件不该把文档切过去"
assert kp.stack.currentWidget() is kp.empty_page, "打开二进制文件后应停在空状态页"
kp.open_file(unknown_text)
app.processEvents()
assert kp.document.current_path == unknown_text, "读得出文本的未知后缀仍要能打开"
window.close()

# ---------- B3 不认识的配置段 ----------
cfg = tmp / "unknown-sections.toml"
cfg.write_text(
    """[storage]
data_dir = ""

[knowledge]
root = "KB"

[ui]
window_title = "B3 样本"

[some_plugin]
enabled = true
width = 520
""",
    encoding="utf-8",
)
restore = os.environ.get("KNOWLEDGE_OS_CONFIG")
os.environ["KNOWLEDGE_OS_CONFIG"] = str(cfg)
config.clear_cache()
try:
    loaded = config.load()
    assert loaded.window_title == "B3 样本", loaded.window_title
    assert loaded.knowledge_root is not None and loaded.knowledge_root.name == "KB", (
        loaded.knowledge_root
    )
    assert not hasattr(loaded, "some_plugin"), "不认识的段不该出现在 Config 上"
    # 写回只动目标行，未知段原样留着，不因未知键丢内容
    config.save_knowledge_root(tmp / "KB2")
    text = cfg.read_text(encoding="utf-8")
    assert "[some_plugin]" in text and "enabled = true" in text, "未知段被改写了"
    assert 'window_title = "B3 样本"' in text, "目标以外的行被改了"
    assert config.load().knowledge_root == (tmp / "KB2").resolve()
finally:
    if restore is None:
        os.environ.pop("KNOWLEDGE_OS_CONFIG", None)
    else:
        os.environ["KNOWLEDGE_OS_CONFIG"] = restore
    config.clear_cache()

finish("formats_boundary_test: B1–B3 全过")
