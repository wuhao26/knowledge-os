"""架构约束测试：模块只能向下依赖，禁止重新引入 Tk、第三方皮肤库与旧笔记链路。

这个测试不检查业务逻辑，只防止重构后重新出现「服务层 import UI」「Qt 页面
反向依赖已删除模块」「大文件无限增长」这类结构性回退。
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "knowledge_os"

# 前缀 -> 禁止依赖的模块前缀
FORBIDDEN = {
    "knowledge_os.services": (
        "PySide6",
        "tkinter",
        "knowledge_os.ui",
        "knowledge_os.ui_qt",
    ),
    "knowledge_os.config": (
        "PySide6",
        "tkinter",
        "knowledge_os.ui",
        "knowledge_os.ui_qt",
    ),
    "knowledge_os.parsers": (
        "PySide6",
        "tkinter",
        "knowledge_os.ui",
        "knowledge_os.ui_qt",
        "knowledge_os.services",
        "knowledge_os.viewers",
        "knowledge_os.formats",
    ),
    "knowledge_os.design": (
        "knowledge_os.ui",
        "knowledge_os.ui_qt",
        "knowledge_os.services",
        "knowledge_os.viewers",
        "knowledge_os.formats",
    ),
    "knowledge_os.viewers": (
        "knowledge_os.formats",
        "knowledge_os.ui",
        "knowledge_os.ui_qt.theme",
        "knowledge_os.ui_qt.knowledge",
        "knowledge_os.ui_qt.main_window",
    ),
    "knowledge_os.ui_qt": ("knowledge_os.ui",),
}
# 新增的模块化包也要控制体量，避免又长成单体文件
MAX_LINES = 500
# 历史大文件只允许维持现状，不允许继续增长；新文件仍按 500 行上限。
# 历史大文件基线已清零；
# 这张表留给将来确有需要的历史大文件。
LEGACY_SIZE_BASELINE: dict[str, int] = {}
SIZE_DIRS = (
    "ui_qt/knowledge",
    "parsers",
    "viewers",
    "formats",
)
# 界面只用 Qt 原生控件：任何模块都不许再 import 这套第三方皮肤库（及其连带依赖）
FORBIDDEN_PACKAGES = ("qfluentwidgets", "qframelesswindow", "darkdetect")
# 明确不再走回头路的几条：已被正主取代的旧出口、第三方皮肤库相关的补丁与样式表。
# 架构守卫只检查「这些文件不该再出现」，不承担记录项目历史的职责。
REMOVED = (
    "formats/code.py",
    "formats/eml.py",
    "formats/epub.py",
    "formats/image.py",
    "formats/office.py",
    "formats/pdf.py",
    "formats/rich_text.py",
    "formats/text.py",
    "ui_qt/knowledge_page.py",
    "design/styles.py",
    "ui_qt/qfw_fix.py",
)


def module_name(path: Path) -> str:
    relative = path.relative_to(ROOT.parent).with_suffix("")
    parts = list(relative.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def imports_of(path: Path, name: str) -> list[tuple[str, int]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = name if path.name == "__init__.py" else name.rsplit(".", 1)[0]
    result: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result.append((alias.name, node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                cut = len(parts) - (node.level - 1)
                base = ".".join(parts[:cut]) if cut > 0 else ""
            else:
                base = ""
            target = ".".join(part for part in (base, node.module or "") if part)
            if target:
                result.append((target, node.lineno))
    return result


def is_under(name: str, prefix: str) -> bool:
    return name == prefix or name.startswith(prefix + ".")


def check_layers() -> list[str]:
    problems: list[str] = []
    for path in ROOT.rglob("*.py"):
        name = module_name(path)
        for target, lineno in imports_of(path, name):
            for owner, forbidden in FORBIDDEN.items():
                if not is_under(name, owner):
                    continue
                for prefix in forbidden:
                    if is_under(target, prefix):
                        problems.append(
                            f"{path.relative_to(ROOT.parent)}:{lineno} {name} 不应依赖 {target}"
                        )
    return problems


def check_sizes() -> list[str]:
    problems: list[str] = []
    for package in SIZE_DIRS:
        for path in (ROOT / package).rglob("*.py"):
            key = path.relative_to(ROOT).as_posix()
            count = len(path.read_text(encoding="utf-8").splitlines())
            baseline = LEGACY_SIZE_BASELINE.get(key)
            if baseline is not None:
                if count > baseline:
                    problems.append(
                        f"{key} 有 {count} 行，超过已登记基线 {baseline} 行；"
                        "历史大文件只能缩小，不能继续增长"
                    )
            elif count > MAX_LINES:
                problems.append(f"{key} 有 {count} 行，超过 {MAX_LINES} 行上限")
    return problems


def check_tk_removed() -> list[str]:
    problems: list[str] = []
    for rel in REMOVED:
        if (ROOT / rel).exists():
            problems.append(f"已移除的模块仍存在：{rel}")
    for path in ROOT.rglob("*.py"):
        name = module_name(path)
        for target, lineno in imports_of(path, name):
            if is_under(target, "tkinter") or target == "tkinter":
                problems.append(f"{path.relative_to(ROOT.parent)}:{lineno} 不应再依赖 tkinter")
            if is_under(target, "knowledge_os.ui") or target == "knowledge_os.app":
                problems.append(
                    f"{path.relative_to(ROOT.parent)}:{lineno} 不应依赖已移除的 {target}"
                )
    return problems


def check_no_fluent() -> list[str]:
    """界面已改 Qt 原生：全仓不允许再出现那套第三方皮肤库的 import。"""
    problems: list[str] = []
    for path in ROOT.rglob("*.py"):
        name = module_name(path)
        for target, lineno in imports_of(path, name):
            for package in FORBIDDEN_PACKAGES:
                if is_under(target, package):
                    problems.append(
                        f"{path.relative_to(ROOT.parent)}:{lineno} 不应再依赖 {target}"
                        "（界面只用 Qt 原生控件）"
                    )
    return problems


def main() -> None:
    problems = check_layers() + check_sizes() + check_tk_removed() + check_no_fluent()
    if problems:
        print("架构检查失败：")
        for problem in problems:
            print(" -", problem)
        raise SystemExit(1)
    print(
        "架构检查通过：分层依赖正常，Tk 与任务/工具链路已移除，分包体量未回退，无第三方皮肤库依赖"
    )


if __name__ == "__main__":
    main()
