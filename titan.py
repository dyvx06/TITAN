"""TITAN command line: build, test, break and repair ANY generated app.

Put this file in the repo root (next to generator/, testing/, apps/ ...).

  python titan.py build "attendance calculator"   build + write tests for it
  python titan.py test                            run the checks
  python titan.py break  [--type logic|js|ui]     plant a bug (for the demo)
  python titan.py repair                          detect and fix, up to 3 tries
  python titan.py demo   [--type ...]             break, then repair
  python titan.py reset                           restore the working version
  python titan.py list                            show all built apps

Add an app name after the command to pick one, for example:
  python titan.py repair attendance-calculator
Without a name, the most recently built app is used.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APPS = ROOT / "apps"
sys.path.insert(0, str(ROOT / "generator"))
from llm import ask  # noqa: E402
import generate as gen  # noqa: E402  (reuses the generator prompt)

MAX_TRIES = 3

TESTGEN_PROMPT = """You are TITAN's test writer. Write automated browser tests for this web app.

APP IDEA: {idea}

APP HTML:
{code}

Write a pytest file using Playwright's sync API. These fixtures are already provided:
- page: a Playwright Page with the app already open (do not create browsers, do not import playwright)
- numbers: numbers(text) returns the list of floats found in a text

Rules:
- Write 3 to 6 tests of the app's CORE BEHAVIOUR for this idea.
- Use only element ids that exist in the HTML. Never invent ids.
- Decide the expected results from the app idea and basic maths/logic, NOT by copying the code.
  Use simple inputs with an obvious answer (example: 30 of 40 classes means 75 percent).
- Compare numbers with numbers(), never exact wording. Allow a tolerance of 0.01.
- Every test must be independent: it starts from a freshly opened page.
- No network, no random values, no dates, no waiting longer than 1 second.
- Each test has a one-line docstring saying what it checks.
- Reply with ONLY Python code. No explanation, no markdown fences.
"""

REPAIR_PROMPT = """You are TITAN's repair engine.
An automatic test failed for this single-file web app.

APP IDEA: {idea}

FAILED TEST OUTPUT:
{failure}

CURRENT APP CODE:
{code}

The failure may be wrong logic, a JavaScript error, or a broken element id.
Fix the app so the tests pass. Rules:
- Keep every element id exactly as the tests expect it.
- Change as little as possible. Do not redesign the app.
- Reply with ONLY the complete corrected HTML file. No explanation, no markdown fences.
"""

BREAK_PROMPT = """You are planting ONE bug in a working web app, for a software-repair demo.
Introduce exactly one subtle logic bug in the JavaScript behaviour
(for example: wrong operator, off-by-one, wrong comparison, missing conversion, wrong order of operations).
Rules:
- The page must still load and show no console errors.
- Keep every element id and the visible layout unchanged.
- Do not add comments that reveal the bug.
- Reply with ONLY the complete HTML file. No explanation, no markdown fences.

APP CODE:
{code}
"""


# ---------- helpers ----------

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "app"


def clean_code(text: str, lang: str) -> str:
    match = re.search(rf"```(?:{lang})?\s*(.*?)```", text, re.DOTALL)
    return (match.group(1) if match else text).strip()


def load_idea(d: Path) -> str:
    try:
        return json.loads((d / "spec.json").read_text(encoding="utf-8"))["idea"]
    except Exception:
        return d.name.replace("-", " ")


def short_failure(output: str) -> str:
    lines = [
        ln for ln in output.splitlines() if ln.startswith(("E ", "FAILED", "ERROR"))
    ]
    return "\n".join(lines) if lines else output[-1500:]


def run_tests(d: Path) -> tuple[bool, str]:
    """Run the generic checks plus this app's own generated tests."""
    targets = [str(APPS / "test_generic.py")]
    generated = d / "test_generated.py"
    if generated.exists():
        targets.append(str(generated))
    env = dict(os.environ, TITAN_APP=str(d))
    result = subprocess.run(
        [sys.executable, "-m", "pytest", *targets, "-q", "--tb=short",
         "-p", "no:cacheprovider"],
        capture_output=True, text=True, cwd=ROOT, env=env,
    )
    return result.returncode == 0, result.stdout + result.stderr


def resolve(name: str | None) -> Path:
    if name:
        for candidate in (APPS / name, APPS / slugify(name)):
            if (candidate / "app.html").exists():
                return candidate
        sys.exit(f"No app called '{name}'. Try: python titan.py list")
    apps = [p for p in APPS.glob("*/app.html")]
    if not apps:
        sys.exit('No apps yet. Build one: python titan.py build "attendance calculator"')
    return max(apps, key=lambda p: p.stat().st_mtime).parent


# ---------- test writing ----------

def generate_tests(d: Path, say=print, tries: int = 3) -> bool:
    idea = load_idea(d)
    code = (d / "app.html").read_text(encoding="utf-8")
    feedback = ""
    for i in range(1, tries + 1):
        say(f"TESTGEN: writing tests for '{idea}' (try {i}/{tries})...")
        reply = ask(TESTGEN_PROMPT.format(idea=idea, code=code) + feedback, role="tester")
        (d / "test_generated.py").write_text(clean_code(reply, "python"), encoding="utf-8")
        ok, out = run_tests(d)
        if ok:
            say("TESTGEN: tests written, and they pass on the fresh app.")
            return True
        say("TESTGEN: the tests failed on the fresh app, rewriting them.")
        feedback = (
            "\n\nYour previous test file failed on this app, which loads fine, "
            "so most likely the TESTS are wrong. Write a corrected test file. "
            "Failure output:\n" + short_failure(out)
        )
    (d / "test_generated.py").unlink(missing_ok=True)
    say("TESTGEN: could not write tests that pass; using the generic checks only.")
    return False


# ---------- build ----------

def build(idea: str, say=print) -> Path:
    d = APPS / slugify(idea)
    d.mkdir(parents=True, exist_ok=True)
    say(f"BUILD: generating '{idea}'...")
    html = gen.clean_reply(ask(gen.SYSTEM_PROMPT + idea, role="generator"))
    (d / "app.html").write_text(html, encoding="utf-8")
    (d / "spec.json").write_text(json.dumps({"idea": idea}, indent=2), encoding="utf-8")
    (d / "test_generated.py").unlink(missing_ok=True)

    ok, _ = run_tests(d)  # generic checks only, no generated tests yet
    if not ok:
        say("BUILD: the fresh app fails the basic checks, repairing it first...")
        if not repair(d, say=say):
            return d
    generate_tests(d, say)
    shutil.copy(d / "app.html", d / "app.good.html")
    say(f"READY: apps/{d.name}/app.html  (open it in your browser)")
    return d


# ---------- repair ----------

def repair(d: Path, max_tries: int = MAX_TRIES, say=print) -> bool:
    app = d / "app.html"
    idea = load_idea(d)
    say("TEST: running checks...")
    ok, out = run_tests(d)
    if ok:
        say("PASSED: all checks green, nothing to fix.")
        return True

    (d / "app.broken.html").write_text(app.read_text(encoding="utf-8"), encoding="utf-8")
    for attempt in range(1, max_tries + 1):
        say(f"FAILED: attempt {attempt}/{max_tries}")
        say("DETECT: " + short_failure(out))
        say("FIX: asking the AI for a patch...")
        prompt = REPAIR_PROMPT.format(
            idea=idea, failure=out[-3000:], code=app.read_text(encoding="utf-8")
        )
        fixed = clean_code(ask(prompt, role="generator"), "html")
        if "<html" not in fixed.lower():
            say("FIX: the AI did not return a full HTML page, trying again.")
            continue
        app.write_text(fixed, encoding="utf-8")
        say("TEST: re-running checks on the patched app...")
        ok, out = run_tests(d)
        if ok:
            say(f"PASSED: fixed after {attempt} attempt(s).")
            return True

    say(f"GAVE UP: still failing after {max_tries} attempts.")
    say("The version before repair is saved as app.broken.html.")
    return False


# ---------- break (for the demo) ----------

def _break_js(html: str):
    """Misspell a variable at its last use -> ReferenceError when that code runs."""
    m = re.search(r"<script[^>]*>(.*?)</script>", html, re.DOTALL)
    if not m:
        return None
    js = m.group(1)
    for var in re.findall(r"\b(?:const|let|var)\s+([A-Za-z_]\w{3,})\s*=", js):
        uses = list(re.finditer(rf"\b{var}\b", js))
        if len(uses) >= 3:
            last = uses[-1]
            new_js = js[: last.start()] + var + "Typo" + js[last.end():]
            return html[: m.start(1)] + new_js + html[m.end(1):]
    return None


def _break_ui(html: str):
    """Rename a button's id in the HTML only -> the script can no longer find it."""
    new, n = re.subn(r'(<button[^>]*\bid=")([^"]+)(")', r"\1\2_x\3", html, count=1)
    return new if n else None


def break_app(d: Path, kind: str = "logic", say=print) -> bool:
    app = d / "app.html"
    html = app.read_text(encoding="utf-8")
    new = None
    if kind == "logic":
        for _ in range(2):
            reply = clean_code(ask(BREAK_PROMPT.format(code=html), role="generator"), "html")
            if "<html" in reply.lower() and reply != html:
                new = reply
                break
    elif kind == "js":
        new = _break_js(html)
    elif kind == "ui":
        new = _break_ui(html)

    if not new:
        say(f"BREAK: could not plant a '{kind}' bug in this app. Try another --type.")
        return False
    app.write_text(new, encoding="utf-8")
    ok, out = run_tests(d)
    if ok:
        say("BREAK: bug planted, but the tests still PASS. They missed it. Try another --type.")
    else:
        say(f"BREAK: '{kind}' bug planted. The checks now fail:")
        say(short_failure(out))
    return True


# ---------- command line ----------

def main() -> None:
    p = argparse.ArgumentParser(prog="titan")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("idea", nargs="+")
    for name in ("test", "repair", "reset"):
        sub.add_parser(name).add_argument("app", nargs="?")
    for name in ("break", "demo"):
        s = sub.add_parser(name)
        s.add_argument("app", nargs="?")
        s.add_argument("--type", default="logic", choices=["logic", "js", "ui"])
    sub.add_parser("list")
    args = p.parse_args()

    if args.cmd == "build":
        build(" ".join(args.idea))
    elif args.cmd == "list":
        for a in sorted(APPS.glob("*/app.html")):
            print(a.parent.name)
    else:
        d = resolve(args.app)
        print(f"[app: {d.name}]")
        if args.cmd == "test":
            ok, out = run_tests(d)
            print("PASSED" if ok else "FAILED\n" + short_failure(out))
        elif args.cmd == "break":
            break_app(d, args.type)
        elif args.cmd == "repair":
            sys.exit(0 if repair(d) else 1)
        elif args.cmd == "demo":
            if break_app(d, args.type):
                repair(d)
        elif args.cmd == "reset":
            shutil.copy(d / "app.good.html", d / "app.html")
            print("Restored the last working version.")


if __name__ == "__main__":
    main()