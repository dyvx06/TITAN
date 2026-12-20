"""Plant a bug in samples/app.html for the live demo.

Put this file in the testing/ folder.
Run from the TITAN folder with:  python testing/break_app.py
"""
import re
from pathlib import Path

APP_FILE = Path(__file__).resolve().parent.parent / "samples" / "app.html"


def main() -> None:
    html = APP_FILE.read_text(encoding="utf-8")

    # Bug 1: remove the "* 100" so 30/40 shows 0.75 instead of 75%
    broken, count = re.subn(r"\s*\*\s*100(?![\d.])", "", html)
    if count == 0:
        print("Could not find '* 100' in app.html.")
        print("Open samples/app.html, find the percentage formula and")
        print("remove the '* 100' part by hand.")
        return

    APP_FILE.write_text(broken, encoding="utf-8")
    print(f"Bug planted ({count} change). The app now shows 0.75 instead of 75%.")
    print("Now run:  python testing/repair.py")


if __name__ == "__main__":
    main()