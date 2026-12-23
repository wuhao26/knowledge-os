"""架构自检：分层依赖、单文件行数、已移除模块是否复活。

规则本体在 `tests/test_architecture.py`（跟着测试一起跑），这里只做两件事：
1. 不用装测试框架、不用 Qt，命令行直接调一遍同一份规则；
2. 顺带打印最大的几个文件，便于提交前看一眼有没有又长成单体。

用法：
    python scripts/check_arch.py
    python scripts/check_arch.py --top 10
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULE_FILE = ROOT / "tests" / "test_architecture.py"


def load_rules():
    if not RULE_FILE.exists():
        raise SystemExit(f"找不到规则文件：{RULE_FILE}")
    spec = importlib.util.spec_from_file_location("arch_rules", RULE_FILE)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def biggest(limit: int) -> list[tuple[int, str]]:
    rows = []
    for path in (ROOT / "src").rglob("*.py"):
        count = len(path.read_text(encoding="utf-8").splitlines())
        rows.append((count, path.relative_to(ROOT / "src").as_posix()))
    rows.sort(reverse=True)
    return rows[:limit]


def main() -> int:
    parser = argparse.ArgumentParser(description="架构自检")
    parser.add_argument("--top", type=int, default=5, help="打印最大的几个文件（默认 5）")
    args = parser.parse_args()

    rules = load_rules()
    problems = rules.check_layers() + rules.check_sizes() + rules.check_tk_removed()

    print(f"单文件上限 {rules.MAX_LINES} 行，检查目录：{', '.join(rules.SIZE_DIRS)}")
    for count, name in biggest(args.top):
        print(f"  {count:>4} 行  {name}")

    if problems:
        print("\n架构检查失败：")
        for problem in problems:
            print(" -", problem)
        return 1
    print("\n架构检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
