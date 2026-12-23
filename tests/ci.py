"""一条 CI：依赖锁对得上 + 静态检查 + 全部测试通过，任一条不满足就返回非零。

    python tests/ci.py               # 锁检查 + ruff + 跑全量测试（默认并行）
    python tests/ci.py --skip-lock   # 只跑静态检查与测试（本机正在改依赖时用）
    python tests/ci.py --skip-lint   # 不跑 ruff（没装 ruff 时也会自动跳过）
    python tests/ci.py --skip-tests  # 只查锁与静态检查（提交前快速自检）
    python tests/ci.py --jobs 1      # 串行跑，输出严格有序

`run_all.py` 自带 `PYTHONPATH=src`、`QT_QPA_PLATFORM=offscreen` 与临时 `KNOWLEDGE_OS_CONFIG`，
所以本脚本不再重复设置；接哪家 CI 都只要一条命令。`--jobs` 原样透传。

静态检查用 ruff（配置在仓库根的 `pyproject.toml`：只开 F/E9/I，行宽 100）。ruff 故意
**不进 requirements.lock**——它不参与运行，锁里多一个包就多一处装不上就起不来的风险；
找不到 ruff 时这一步跳过并说明，装了的那台机器才拦截。
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "requirements.lock"
RUN_ALL = ROOT / "tests" / "run_all.py"
IGNORE = {"pip", "setuptools", "wheel"}
# 开发工具：不参与运行，锁里故意不收（多一个包就多一处装不上就起不来的风险）。
# 它们在 .venv 里装着不算「锁不一致」，但会单独说明，免得以为漏了记录。
DEV_TOOLS = {
    "ruff",
    "pre-commit",
    "pyinstaller",
    "pyinstaller-hooks-contrib",
    "altgraph",
    "pefile",
    "pywin32-ctypes",
    "packaging",
}


def find_ruff() -> str | None:
    """找 ruff：先看 `KNOWLEDGE_OS_RUFF`，再找 PATH。都没有就返回 None（跳过静态检查）。"""
    override = os.environ.get("KNOWLEDGE_OS_RUFF")
    if override and Path(override).exists():
        return override
    return shutil.which("ruff")


def python_marker_ok(marker: str) -> bool:
    """锁里的环境标记只有 `python_version <op> "x.y"` 这一种写法，认不出来就报错而不是猜。"""
    m = re.fullmatch(r"""\s*python_version\s*(<=|>=|==|<|>)\s*["'](\d+\.\d+)["']\s*""", marker)
    if not m:
        raise SystemExit(f"requirements.lock 里的环境标记认不出来：{marker.strip()!r}")
    op, want = m.group(1), tuple(int(part) for part in m.group(2).split("."))
    have = sys.version_info[:2]
    return {
        "<": have < want,
        "<=": have <= want,
        ">": have > want,
        ">=": have >= want,
        "==": have == want,
    }[op]


def read_lock() -> dict[str, str]:
    """读锁文件；带环境标记且当前解释器不满足的条目直接跳过（如 3.11+ 不需要 tomli）。"""
    pins: dict[str, str] = {}
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        spec, _, marker = line.partition(";")
        if "==" not in spec:
            continue
        name, version = spec.split("==", 1)
        if marker.strip() and not python_marker_ok(marker):
            continue
        pins[name.strip().lower()] = version.strip()
    return pins


def installed() -> dict[str, str]:
    out = subprocess.run(
        [sys.executable, "-m", "pip", "freeze"],
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        raise SystemExit(f"读不到已装依赖：\n{out.stderr}")
    pins: dict[str, str] = {}
    for line in out.stdout.splitlines():
        line = line.strip()
        if "==" not in line:
            continue
        name, version = line.split("==", 1)
        name = name.strip().lower()
        if name in IGNORE:
            continue
        pins[name] = version.strip()
    return pins


def check_lock() -> list[str]:
    """返回不一致项；空列表表示对得上。"""
    want = read_lock()
    have = installed()
    problems: list[str] = []
    for name, version in sorted(want.items()):
        if name not in have:
            problems.append(f"缺少 {name}=={version}（没装）")
        elif have[name] != version:
            problems.append(f"{name} 装着 {have[name]}，锁要求 {version}")
    extras = sorted(set(have) - set(want) - DEV_TOOLS)
    if extras:
        problems.append(
            "锁外多装了："
            + "、".join(f"{n}=={have[n]}" for n in extras)
            + "（装完请重新生成 requirements.lock）"
        )
    return problems


def dev_extras() -> list[str]:
    """锁外装着的开发工具（不影响运行，只是提示一下）。"""
    want = set(read_lock())
    return sorted((set(installed()) - want - IGNORE) & DEV_TOOLS)


def run_lint() -> int:
    """跑 ruff；没装就跳过（返回 0 并说明），装了就把结论写成一行。"""
    ruff = find_ruff()
    if ruff is None:
        print("[CI] 没找到 ruff，静态检查跳过（装法：pip install ruff，或设 KNOWLEDGE_OS_RUFF）")
        return 0
    print("[CI] 静态检查：ruff check src tests run.py")
    proc = subprocess.run(
        [ruff, "check", "src", "tests", "run.py"],
        cwd=str(ROOT),
        check=False,
    )
    if proc.returncode == 0:
        print("[CI] 静态检查通过")
    return proc.returncode


def run_tests(jobs: int | None = None) -> int:
    cmd = [sys.executable, str(RUN_ALL)]
    if jobs is not None:
        cmd += ["--jobs", str(jobs)]
    print(f"[CI] 跑全量测试：{RUN_ALL.name}" + (f" --jobs {jobs}" if jobs else ""))
    proc = subprocess.run(cmd, cwd=str(ROOT), check=False)
    return proc.returncode


def parse_jobs(argv: list[str]) -> int | None:
    """取 `--jobs N` / `--jobs=N`，没写就返回 None（交给 run_all 的默认值）。"""
    for i, arg in enumerate(argv):
        if arg == "--jobs":
            if i + 1 >= len(argv):
                raise SystemExit("[CI] --jobs 需要一个正整数")
            value = argv[i + 1]
        elif arg.startswith("--jobs="):
            value = arg.split("=", 1)[1]
        else:
            continue
        try:
            jobs = int(value)
        except ValueError:
            raise SystemExit(f"[CI] --jobs 需要一个正整数，收到 {value!r}")
        if jobs < 1:
            raise SystemExit(f"[CI] --jobs 需要一个正整数，收到 {jobs}")
        return jobs
    return None


def main(argv: list[str]) -> int:
    skip_lock = "--skip-lock" in argv
    skip_lint = "--skip-lint" in argv
    skip_tests = "--skip-tests" in argv
    jobs = parse_jobs(argv)
    failed = False

    if not skip_lock:
        problems = check_lock()
        if problems:
            failed = True
            print("[CI] 依赖锁不一致：")
            for item in problems:
                print(f"  - {item}")
        else:
            print(f"[CI] 依赖锁一致（{len(read_lock())} 个包）")
            extra = dev_extras()
            if extra:
                print("[CI] 另外装着开发工具（不入锁，正常）：" + "、".join(extra))

    if not skip_lint:
        if run_lint() != 0:
            failed = True
            print("[CI] 静态检查未通过")

    if not skip_tests:
        code = run_tests(jobs)
        if code != 0:
            failed = True
            print(f"[CI] 测试未通过，run_all 返回 {code}")
        else:
            print("[CI] 测试全部通过")

    print("[CI] " + ("失败" if failed else "通过"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
