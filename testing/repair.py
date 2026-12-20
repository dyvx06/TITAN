"""TITAN self-repair loop: test -> diagnose -> fix -> retest (max 3 tries).

Put this file in the testing/ folder.
Run from the TITAN folder with:  python testing/repair.py
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "generator"))
from llm import ask  # noqa: E402

APP_FILE = ROOT / "samples" / "app.html"
BACKUP_FILE = ROOT / "samples" / "app.broken.html"
TEST_FILE = ROOT / "testing" / "test_app.py"
MAX_TRIES = 3

REPAIR_PROMPT = """You are TITAN's repair engine.
An automatic test failed for this single-file web app.

FAILED TEST OUTPUT:
{failure}

CURRENT APP CODE:
{code}

Fix the app so the tests pass. Rules:
- Keep every element id exactly as it is (the tests find elements by id).
- Change as little as possible. Do not redesign the app.
- Show percentages as numbers with a percent sign, for example 75% (not 0.75).
- Reply with ONLY the complete corrected HTML file. No explanation, no markdown fences.
"""


def run_tests() -> tuple[bool, str]:
    """Run the three checks. Returns (passed, output text)."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", str(TEST_FILE), "-q", "--tb=short", "-x"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    return result.returncode == 0, result.stdout + result.stderr


def clean_reply(text: str) -> str:
    match = re.search(r"```(?:html)?\s*(.*?)```", text, re.DOTALL)
    return (match.group(1) if match else text).strip()


def repair(max_tries: int = MAX_TRIES, say=print) -> bool:
    """Run the loop. `say` receives each progress message (the interface
    can pass its own function later to show a live progress panel)."""
    say("TEST: running checks...")
    passed, output = run_tests()
    if passed:
        say("PASSED: all checks green, nothing to fix.")
        return True

    BACKUP_FILE.write_text(APP_FILE.read_text(encoding="utf-8"), encoding="utf-8")

    for attempt in range(1, max_tries + 1):
        say(f"FAILED: attempt {attempt}/{max_tries}")
        # Show only the useful part of the failure
        short = "\n".join(
            line for line in output.splitlines() if line.startswith(("E ", "FAILED"))
        ) or output[-1500:]
        say(f"DETECT: {short}")

        say("FIX: asking the AI for a patch...")
        prompt = REPAIR_PROMPT.format(
            failure=output[-3000:], code=APP_FILE.read_text(encoding="utf-8")
        )
        fixed = clean_reply(ask(prompt, role="generator"))
        if "<html" not in fixed.lower():
            say("FIX: the AI did not return a full HTML page, trying again.")
            continue
        APP_FILE.write_text(fixed, encoding="utf-8")

        say("TEST: re-running checks on the patched app...")
        passed, output = run_tests()
        if passed:
            say(f"PASSED: fixed after {attempt} attempt(s).")
            return True

    say(f"GAVE UP: still failing after {max_tries} attempts.")
    say(f"The original app was saved as {BACKUP_FILE.name} for inspection.")
    return False


if __name__ == "__main__":
    sys.exit(0 if repair() else 1)