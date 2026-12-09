
import os
import sys
import runpy
import traceback
from pathlib import Path


ROOT = Path(__file__).resolve().parent
MAIN_FILE = ROOT / "main.py"
ERROR_FILE = ROOT / "startup_error.log"


class Tee:
    def __init__(self, console, logfile):
        self.console = console
        self.logfile = logfile

    def write(self, message):
        self.console.write(message)
        self.logfile.write(message)
        self.flush()

    def flush(self):
        self.console.flush()
        self.logfile.flush()

    def isatty(self):
        return False

    @property
    def encoding(self):
        return "utf-8"


def main():
    os.chdir(ROOT)

    with open(ERROR_FILE, "a", encoding="utf-8") as log:
        original_stdout = sys.stdout
        original_stderr = sys.stderr

        sys.stdout = Tee(original_stdout, log)
        sys.stderr = Tee(original_stderr, log)

        try:
            print("\n" + "=" * 50)
            print("LEGENDS SYSTEM-BOT STARTUP")
            print("=" * 50)
            print(f"Python: {sys.version}")
            print(f"Directory: {ROOT}")
            print(f"Main file: {MAIN_FILE}")
            print(f"Main exists: {MAIN_FILE.is_file()}")
            print(f"DISCORD_TOKEN exists: {bool(os.getenv('DISCORD_TOKEN'))}")

            if not MAIN_FILE.is_file():
                raise FileNotFoundError("main.py was not found!")

            print("\nStarting main.py...\n")

            runpy.run_path(
                str(MAIN_FILE),
                run_name="__main__"
            )

        except BaseException:
            print("\nFATAL STARTUP ERROR:")
            traceback.print_exc()
            log.flush()
            return 1

        finally:
            sys.stdout = original_stdout
            sys.stderr = original_stderr

    return 0


if __name__ == "__main__":
    sys.exit(main())
