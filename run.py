"""桌面端启动入口：python run.py"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))


def main() -> None:
    from knowledge_os.app.main import main as run

    run()


if __name__ == "__main__":
    main()
