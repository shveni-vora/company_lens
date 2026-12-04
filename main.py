from __future__ import annotations

import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
APP_PATH = PROJECT_ROOT / "frontend" / "app.py"


def main() -> int:
    if not APP_PATH.is_file():
        print(f"Application entry point not found: {APP_PATH}")
        return 1

    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(APP_PATH),
        *sys.argv[1:],
    ]

    return subprocess.call(command, cwd=PROJECT_ROOT)


if __name__ == "__main__":
    raise SystemExit(main())