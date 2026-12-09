
import os
import sys
import subprocess
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAIN_FILE = ROOT / "main.py"


def main():
    print("=" * 50, flush=True)
    print("LEGENDS SYSTEM-BOT LAUNCHER", flush=True)
    print("=" * 50, flush=True)

    print(f"Python: {sys.version}", flush=True)
    print(f"Working directory: {ROOT}", flush=True)
    print(f"Main file: {MAIN_FILE}", flush=True)

    if not MAIN_FILE.is_file():
        print("ERROR: main.py was not found!", flush=True)
        return 1

    if not os.getenv("DISCORD_TOKEN"):
        print("ERROR: DISCORD_TOKEN is missing!", flush=True)
        return 1

    print("main.py found.", flush=True)
    print("DISCORD_TOKEN is configured.", flush=True)
    print("Starting System-BOT...", flush=True)
    print("=" * 50, flush=True)

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"

    try:
        result = subprocess.run(
            [sys.executable, "-u", str(MAIN_FILE)],
            cwd=str(ROOT),
            env=env,
            check=False
        )

        print("=" * 50, flush=True)
        print(
            f"System-BOT exited with code: {result.returncode}",
            flush=True
        )
        return result.returncode

    except Exception:
        print("LAUNCHER ERROR:", flush=True)
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
 
