"""配置解析缓存：同文件不重复解析，改配置即时生效。

覆盖 Q1 重复读取命中缓存、Q2 改文件即时生效、Q3 写配置后缓存失效、
Q4 覆盖路径互不污染、Q5 缺文件走默认值。
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
from _support import mkdtemp  # noqa: E402

import knowledge_os.config as config  # noqa: E402

# 探针用「窗口标题」：它是界面上真会被读到的字段，改值能直接被断言看见。
# 字号一类只影响观感的字段不进配置，避免出现「改了没效果」的死键。
PROBE = "ui.window_title"


def _with_config(path: Path):
    """临时把 KNOWLEDGE_OS_CONFIG 指到 path，返回还原函数。"""
    old = os.environ.get("KNOWLEDGE_OS_CONFIG")
    os.environ["KNOWLEDGE_OS_CONFIG"] = str(path)
    config.clear_cache()

    def restore():
        if old is None:
            os.environ.pop("KNOWLEDGE_OS_CONFIG", None)
        else:
            os.environ["KNOWLEDGE_OS_CONFIG"] = old
        config.clear_cache()

    return restore


def test_hit_returns_same_object():
    """Q1：同一文件连读两次拿到同一个 Config 实例。"""
    tmp = Path(mkdtemp(prefix="knowledge_os-cfg-hit-"))
    cfg = tmp / "config.toml"
    cfg.write_text('[ui]\nwindow_title = "甲"\n', encoding="utf-8")
    restore = _with_config(cfg)
    try:
        first = config.load()
        second = config.load()
        assert first is second, "缓存没命中，load() 返回了新实例"
        assert first.window_title == "甲", PROBE
    finally:
        restore()
    print("配置缓存命中: ok")


def test_edit_takes_effect():
    """Q2：改文件后读到新值，不返回旧缓存。"""
    tmp = Path(mkdtemp(prefix="knowledge_os-cfg-edit-"))
    cfg = tmp / "config.toml"
    cfg.write_text('[ui]\nwindow_title = "甲"\n', encoding="utf-8")
    restore = _with_config(cfg)
    try:
        assert config.load().window_title == "甲", PROBE
        # 覆盖写一份更长的新内容（size 一定变化，mtime 也变）
        time.sleep(0.01)
        cfg.write_text('[ui]\nwindow_title = "乙"\nwarm_views = 0\n', encoding="utf-8")
        changed = config.load()
        assert changed.window_title == "乙", changed.window_title
        assert changed.ui_warm_views == 0, changed.ui_warm_views
    finally:
        restore()
    print("改配置即时生效: ok")


def test_save_invalidates():
    """Q3：save_knowledge_root 写完后，紧接着 load() 能读到刚写的值。"""
    tmp = Path(mkdtemp(prefix="knowledge_os-cfg-save-"))
    cfg = tmp / "config.toml"
    cfg.write_text('[ui]\nwindow_title = "甲"\n', encoding="utf-8")
    restore = _with_config(cfg)
    try:
        assert config.load().knowledge_root is None
        config.save_knowledge_root(tmp / "KB")
        assert config.load().knowledge_root == (tmp / "KB").resolve()
        # 换一个根目录，写回后仍是新值（缓存不是只失效一次的假象）
        config.save_knowledge_root(tmp / "KB2")
        assert config.load().knowledge_root == (tmp / "KB2").resolve()
        # 同一份文件里的其它键没被写回动作带走
        assert config.load().window_title == "甲", config.load().window_title
    finally:
        restore()
    print("写配置后缓存失效: ok")


def test_override_isolated():
    """Q4：KNOWLEDGE_OS_CONFIG 指到另一份文件时，不与默认路径互相污染。"""
    tmp = Path(mkdtemp(prefix="knowledge_os-cfg-iso-"))
    cfg = tmp / "config.toml"
    cfg.write_text('[ui]\nwindow_title = "甲"\n', encoding="utf-8")
    restore = _with_config(cfg)
    try:
        assert config.load().window_title == "甲", PROBE
        # 同进程换到另一份配置：路径不同，键不同，必须重读
        other = tmp / "other.toml"
        other.write_text('[ui]\nwindow_title = "乙"\n', encoding="utf-8")
        os.environ["KNOWLEDGE_OS_CONFIG"] = str(other)
        assert config.load().window_title == "乙", config.load().window_title
        # 换回来还是原来那份的值
        os.environ["KNOWLEDGE_OS_CONFIG"] = str(cfg)
        assert config.load().window_title == "甲", config.load().window_title
    finally:
        restore()
    print("覆盖路径隔离: ok")


def test_missing_file_cached():
    """Q5：文件不存在时也给默认值，并且不因缺失而反复走 IO 分支报错。"""
    tmp = Path(mkdtemp(prefix="knowledge_os-cfg-none-"))
    cfg = tmp / "nope.toml"
    restore = _with_config(cfg)
    try:
        first = config.load()
        second = config.load()
        assert first is second
        assert first.window_title == "个人知识库", first.window_title
    finally:
        restore()
    print("缺文件用默认值: ok")


if __name__ == "__main__":
    test_hit_returns_same_object()
    test_edit_takes_effect()
    test_save_invalidates()
    test_override_isolated()
    test_missing_file_cached()
    print("全部通过")
