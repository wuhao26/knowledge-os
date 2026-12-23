"""一条命令跑全量测试。

每个脚本单独起一个进程：Qt 一个进程只能有一个 QApplication，混跑会互相踩；
进程隔离也让崩溃（比如退出期 0xC0000005）不会带走整轮结果。

每个 Qt 脚本光 import 就要 1.5–1.8s，串行时这部分白等二十多次，所以默认并行。

用法：
    python tests/run_all.py              # 默认并行 min(4, 核数)
    python tests/run_all.py -k search    # 只跑文件名含 search 的
    python tests/run_all.py --jobs 1     # 串行（输出严格有序，排查用）
    python tests/run_all.py --no-retry   # 不做重跑，抖动也照常算失败
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
SRC = ROOT / "src"

# 界面断言统一按 *_test.py 命名，下面的 glob 会全部收进来，不需要额外清单
EXTRA: tuple[str, ...] = ()
ARGS: dict[str, list[str]] = {}
TAIL_LINES = 25
# 并行度上限：4 核机上再往上收益迅速衰减，而争用会把单个脚本拖慢、诱发时序抖动
MAX_JOBS = 4


def default_jobs() -> int:
    return max(1, min(MAX_JOBS, os.cpu_count() or 1))


def discover(keyword: str = "") -> list[Path]:
    names = set()
    for p in TESTS.glob("*_test.py"):
        names.add(p.name)
    for p in TESTS.glob("test_*.py"):
        names.add(p.name)
    for extra in EXTRA:
        if (TESTS / extra).exists():
            names.add(extra)
    names.discard("run_all.py")
    files = [TESTS / n for n in sorted(names)]
    if keyword:
        files = [p for p in files if keyword in p.name]
    return files


def make_env(cfg_path: Path, jobs: int) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC)
    env["PYTHONIOENCODING"] = "utf-8"
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    # 指到临时目录里一份（一开始并不存在的）配置：全部按默认值跑，
    # 既不读开发机 config.toml，也不会把测试写出的配置留在仓库里。
    # 必须是**每个脚本一份**：并行时多个进程共用一份 toml，A 刚写完知识库根、
    # B 又写一遍，A 随后 load() 就拿到别人的根，测试会以「树里节点数不对」「双链跳不过去」
    # 的形式随机红，看起来像时序问题，其实是配置串了。
    # 并行度告诉脚本自己：有些用例量的是「主线程停顿」这类与机器负载相关的指标，
    # 预算得按并行度放宽（串行 200ms，8 路并行 1.6s 仍能抓到秒级的真回归）
    env["KNOWLEDGE_OS_TEST_JOBS"] = str(jobs)
    env["KNOWLEDGE_OS_CONFIG"] = str(cfg_path)
    return env


def run_one(path: Path, timeout: int, cfg_dir: Path, jobs: int) -> tuple[int, str, float]:
    start = time.time()
    # 每个脚本一个专属 TEMP：脚本里 mkdtemp 出来的知识库、缓存、截图全落在里面，
    # 跑完整个删掉。以前这些目录建在系统 %TEMP% 里没人收，一轮全量就堆几十个，
    # 一天跑几轮能攒到上千个 / 上百 MB。
    work = cfg_dir / f"{path.stem}.tmp"
    work.mkdir(parents=True, exist_ok=True)
    env = make_env(cfg_dir / f"{path.stem}.toml", jobs)
    env["TEMP"] = env["TMP"] = str(work)
    try:
        try:
            proc = subprocess.run(
                [sys.executable, str(path)] + ARGS.get(path.name, []),
                cwd=str(ROOT),
                env=env,
                timeout=timeout,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            out = proc.stdout.decode("utf-8", "replace")
            return proc.returncode, out, time.time() - start
        except subprocess.TimeoutExpired as exc:
            out = (exc.stdout or b"").decode("utf-8", "replace")
            return 124, out + f"\n[超时] 超过 {timeout}s 仍未结束", time.time() - start
    finally:
        shutil.rmtree(work, ignore_errors=True)


def tail(text: str, n: int = TAIL_LINES) -> str:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return "\n".join(lines[-n:])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="跑 knowledge_os 全量测试")
    ap.add_argument("-k", "--keyword", default="", help="只跑文件名含该词的")
    ap.add_argument(
        "--jobs",
        type=int,
        default=default_jobs(),
        help=f"并行进程数，默认 min({MAX_JOBS}, 核数)；1 为串行",
    )
    ap.add_argument("--timeout", type=int, default=600, help="单个脚本超时秒数")
    ap.add_argument("--no-retry", action="store_true", help="失败不重跑")
    ap.add_argument("-v", "--verbose", action="store_true", help="通过的也打印输出尾部")
    args = ap.parse_args(argv)
    if args.jobs < 1:
        ap.error("--jobs 必须是正整数")

    files = discover(args.keyword)
    if not files:
        print("没有匹配的测试文件")
        return 1

    print(
        f"跑 {len(files)} 个测试文件（{'并行 ' + str(args.jobs) if args.jobs > 1 else '串行'}）\n"
    )
    started = time.time()
    cfg_dir = Path(tempfile.mkdtemp(prefix="knowledge_os-tests-"))
    if args.jobs > 1:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(lambda p: run_one(p, args.timeout, cfg_dir, args.jobs), files))
    else:
        results = [run_one(p, args.timeout, cfg_dir, args.jobs) for p in files]

    ok, flaky, failed = [], [], []
    for path, (code, out, secs) in zip(files, results):
        name = path.name
        if code == 0:
            ok.append(name)
            print(f"  ok    {name:<36}{secs:6.1f}s")
            if args.verbose:
                print(tail(out, 5))
            continue
        retried = None
        if not args.no_retry:
            retried = run_one(path, args.timeout, cfg_dir, args.jobs)
            if retried[0] == 0:
                flaky.append(name)
                print(f"  抖动  {name:<36}{secs:6.1f}s  重跑一次通过")
                continue
        failed.append((name, code, out, secs))
        print(f"  FAIL  {name:<36}{secs:6.1f}s  exit={code}")

    total = time.time() - started
    shutil.rmtree(cfg_dir, ignore_errors=True)
    print()
    if failed:
        for name, code, out, secs in failed:
            print(f"—— {name} (exit={code}) ——")
            print(tail(out))
            print()
    print(
        f"合计 {len(files)}：通过 {len(ok)}，失败 {len(failed)}，抖动 {len(flaky)}，用时 {total:.1f}s"
    )
    if failed:
        print("失败：" + "、".join(n for n, *_ in failed))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
