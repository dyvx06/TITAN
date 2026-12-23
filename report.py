"""TITAN test report: test any built app and write a report. It never changes the app.

Put this file in the repo root (next to titan.py). Run:

  python report.py                  report for the most recently built app
  python report.py gpa-calculator   report for one app
  python report.py --all            report for every app, then a summary table

For each app it writes two files into apps/<name>/:
  report.html   a readable report to open in a browser or show the panel
  report.json   the same results as data (for the interface and progress panel)

What it checks:
  1. Functional tests   apps/test_generic.py + the app's own test_generated.py
  2. Quality checks     load time, console errors, duplicate ids, labels,
                        mobile (phone-width) layout, external network calls, title
  3. Basic code scan    simple pattern checks on the page's code (eval, document.write,
                        alert/prompt, innerHTML, hardcoded keys, external scripts).
                        This is a quick pattern scan, not a full security scanner.
Verdict: FAIL if a test fails or the console shows an error;
         PASS WITH WARNINGS if only warnings; otherwise PASS.
"""
import argparse
import ast
import html as htmllib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
APPS = ROOT / "apps"

PASS, WARN, FAIL = "pass", "warn", "fail"


# ---------------------------------------------------------------- helpers

def load_idea(d: Path) -> str:
    try:
        return json.loads((d / "spec.json").read_text(encoding="utf-8"))["idea"]
    except Exception:
        return d.name.replace("-", " ")


def docstrings(path: Path) -> dict:
    """test function name -> its one-line docstring (shown as 'what it checks')."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return {n.name: (ast.get_docstring(n) or "").splitlines()[0] if ast.get_docstring(n) else ""
            for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}


def plain_failure(text: str) -> str:
    """Turn a pytest failure into one readable sentence where possible."""
    m = re.search(r"where\s+([-\d.]+)\s*=\s*abs\(\(?\s*([-\d.]+)\s*-\s*([-\d.]+)", text)
    if m:
        return f"Got {m.group(2)} but expected {m.group(3)} (off by {m.group(1)})."
    m = re.search(r"expected (.+?), got (.+)", text)
    if m:
        return f"Expected {m.group(1)}, got {m.group(2)}"[:300]
    lines = [ln[1:].strip() for ln in text.splitlines() if ln.startswith("E ")]
    useful = [ln for ln in lines if ln and not ln.startswith("+")]
    if useful:
        return " | ".join(useful[:3])[:300]
    return text.strip().splitlines()[-1][:300] if text.strip() else ""


def nice_name(test_name: str) -> str:
    return test_name.replace("test_", "", 1).replace("_", " ").capitalize()


# ---------------------------------------------------------------- 1. functional tests

def run_functional(d: Path) -> list:
    targets = [APPS / "test_generic.py"]
    gen = d / "test_generated.py"
    if gen.exists():
        targets.append(gen)
    docs = {}
    for t in targets:
        docs.update(docstrings(t))
    with tempfile.TemporaryDirectory() as tmp:
        xml_path = Path(tmp) / "r.xml"
        env = dict(os.environ, TITAN_APP=str(d))
        subprocess.run(
            [sys.executable, "-m", "pytest", *map(str, targets), "-q", "--tb=short",
             "-p", "no:cacheprovider", f"--junitxml={xml_path}"],
            capture_output=True, text=True, cwd=ROOT, env=env)
        if not xml_path.exists():
            return [dict(group="generic", name="tests could not run", what="", status=FAIL,
                         detail="pytest produced no result. Run `pytest apps/test_generic.py` to see why.")]
        results = []
        for case in ET.parse(xml_path).getroot().iter("testcase"):
            bad = case.find("failure")
            if bad is None:
                bad = case.find("error")
            skipped = case.find("skipped") is not None
            group = "generic" if "test_generic" in (case.get("classname") or "") else "generated"
            results.append(dict(
                group=group, name=nice_name(case.get("name")), what=docs.get(case.get("name"), ""),
                status=FAIL if bad is not None else WARN if skipped else PASS,
                detail=plain_failure((bad.get("message") or "") + "\n" + (bad.text or "")) if bad is not None else ""))
        return results


# ---------------------------------------------------------------- 2. quality checks

PAGE_PROBE = """() => {
  const ids = [...document.querySelectorAll('[id]')].map(e => e.id);
  const dup = [...new Set(ids.filter((x, i) => ids.indexOf(x) !== i))];
  const fields = [...document.querySelectorAll('input,select,textarea')]
    .filter(e => !['hidden', 'button', 'submit'].includes(e.type));
  const unlabeled = fields.filter(e => !(e.labels && e.labels.length) && !e.getAttribute('aria-label')
                                        && !e.getAttribute('aria-labelledby')).map(e => e.id || e.name || e.type);
  const emptyBtn = [...document.querySelectorAll('button')].filter(b => !b.innerText.trim() && !b.getAttribute('aria-label')).length;
  return { title: document.title.trim(), lang: document.documentElement.lang, dup, unlabeled, emptyBtn,
           fields: fields.length, buttons: document.querySelectorAll('button').length,
           text: document.body.innerText.trim().length };
}"""


def quality_checks(app: Path) -> list:
    out = []
    uri = app.resolve().as_uri()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        logs, requests = [], []
        page.on("console", lambda m: logs.append((m.type, m.text)))
        page.on("pageerror", lambda e: logs.append(("error", str(e))))
        page.on("request", lambda r: requests.append(r.url))
        t0 = time.perf_counter()
        page.goto(uri)
        page.wait_for_load_state("load")
        ms = round((time.perf_counter() - t0) * 1000)
        info = page.evaluate(PAGE_PROBE)

        def add(name, status, detail):
            out.append(dict(name=name, status=status, detail=detail))

        add("Loads quickly", PASS if ms < 1500 else WARN, f"Loaded in {ms} ms.")
        add("Page is not blank", PASS if info["text"] > 0 else FAIL, f"{info['text']} characters of visible text.")
        errors = [t for k, t in logs if k == "error"]
        warns = [t for k, t in logs if k == "warning"]
        add("No console errors", PASS if not errors else FAIL, "None." if not errors else "; ".join(errors)[:300])
        add("No console warnings", PASS if not warns else WARN, "None." if not warns else "; ".join(warns)[:300])
        add("Has a page title", PASS if info["title"] else WARN, info["title"] or "The <title> is empty.")
        add("Declares a language", PASS if info["lang"] else WARN, info["lang"] or "No lang attribute on <html>.")
        add("Element ids are unique", PASS if not info["dup"] else FAIL,
            "All ids are unique." if not info["dup"] else "Repeated ids: " + ", ".join(info["dup"]))
        add("Inputs have labels", PASS if not info["unlabeled"] else WARN,
            f"All {info['fields']} inputs have a label." if not info["unlabeled"] else "No label for: " + ", ".join(info["unlabeled"]))
        add("Buttons have text", PASS if not info["emptyBtn"] else WARN,
            f"All {info['buttons']} buttons have text." if not info["emptyBtn"] else f"{info['emptyBtn']} button(s) with no text.")
        external = sorted({u for u in requests if not u.startswith(("file:", "data:", "about:", "blob:"))})
        add("Works without internet", PASS if not external else WARN,
            "No network requests." if not external else "Requests: " + ", ".join(external)[:300])

        mobile = browser.new_context(viewport={"width": 375, "height": 667}).new_page()
        mobile.goto(uri)
        wide = mobile.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        add("Fits a phone screen (375 px)", PASS if wide <= 1 else WARN,
            "No sideways scrolling." if wide <= 1 else f"Page is {wide}px wider than a phone screen.")
        browser.close()
    return out


# ---------------------------------------------------------------- 3. basic code scan

SCAN = [
    (r"\beval\s*\(", WARN, "Uses eval(), which can run unsafe code."),
    (r"document\.write\s*\(", WARN, "Uses document.write()."),
    (r"\bnew\s+Function\s*\(", WARN, "Builds code from text with new Function()."),
    (r"\b(alert|prompt|confirm)\s*\(", WARN, "Uses alert/prompt/confirm, which blocks the page and hides results from tests."),
    (r"\.innerHTML\s*[+]?=", WARN, "Writes with innerHTML. Unsafe if the text comes from the user."),
    (r"<script[^>]+src\s*=\s*[\"']https?:", WARN, "Loads a script from the internet."),
    (r"(api[_-]?key|secret|password|token)\s*[:=]\s*[\"'][^\"']{6,}[\"']", FAIL, "Looks like a hardcoded secret."),
    (r"\b(localStorage|sessionStorage)\b", PASS, "Stores data in the browser (info only)."),
]


def code_scan(app: Path) -> list:
    code = app.read_text(encoding="utf-8")
    scripts = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", code, re.DOTALL | re.IGNORECASE))
    out = []
    for pattern, severity, message in SCAN:
        hits = [(code[:m.start()].count("\n") + 1) for m in re.finditer(pattern, code, re.IGNORECASE)]
        if hits and severity != PASS:
            out.append(dict(name=message, status=severity, detail="Line " + ", ".join(map(str, hits[:5]))))
    if not scripts.strip():
        out.append(dict(name="No JavaScript found", status=WARN, detail="The page has no <script>, so it cannot calculate anything."))
    if not out:
        out.append(dict(name="No risky patterns found", status=PASS, detail=f"{len(code.splitlines())} lines scanned."))
    return out


# ---------------------------------------------------------------- report

def verdict(results) -> str:
    statuses = [r["status"] for section in results.values() for r in section]
    if FAIL in statuses:
        return "FAIL"
    return "PASS WITH WARNINGS" if WARN in statuses else "PASS"


def build_report(d: Path) -> dict:
    app = d / "app.html"
    sections = {"functional": run_functional(d), "quality": quality_checks(app), "code": code_scan(app)}
    count = lambda sec, st: sum(r["status"] == st for r in sections[sec])
    tests = sections["functional"]
    return dict(
        app=d.name, idea=load_idea(d), created=datetime.now().strftime("%d %b %Y, %H:%M"),
        file_kb=round(app.stat().st_size / 1024, 1), verdict=verdict(sections),
        summary=dict(tests_total=len(tests), tests_passed=sum(t["status"] == PASS for t in tests),
                     tests_failed=sum(t["status"] == FAIL for t in tests),
                     failures=sum(r["status"] == FAIL for s in sections.values() for r in s),
                     warnings=sum(r["status"] == WARN for s in sections.values() for r in s)),
        **sections)


ICON = {PASS: "✓", WARN: "!", FAIL: "✕"}
LABEL = {PASS: "Pass", WARN: "Warning", FAIL: "Fail"}


def rows(items, columns):
    body = []
    for r in items:
        cells = "".join("<td>%s</td>" % htmllib.escape(str(r.get(c, ""))) for c in columns)
        body.append('<tr><td><span class="b %s">%s %s</span></td>%s</tr>' % (r["status"], ICON[r["status"]], LABEL[r["status"]], cells))
    return "\n".join(body)


def write_html(rep: dict, path: Path):
    s = rep["summary"]
    vclass = {"PASS": "pass", "PASS WITH WARNINGS": "warn", "FAIL": "fail"}[rep["verdict"]]
    gen = [r for r in rep["functional"] if r["group"] == "generated"]
    gen_note = "" if gen else '<p class="note">This app has no generated tests yet, so only the general checks ran.</p>'
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TITAN report: {htmllib.escape(rep['app'])}</title>
<style>
:root{{--bg:#f6f7f9;--card:#fff;--text:#1d2330;--muted:#5d6678;--line:#e3e6ec;--pass:#12805c;--passbg:#e3f5ee;--warn:#9a6700;--warnbg:#fdf3d7;--fail:#c0392b;--failbg:#fde7e4}}
@media (prefers-color-scheme:dark){{:root{{--bg:#12151c;--card:#1b2029;--text:#e8ebf2;--muted:#9aa4b8;--line:#2b3140;--pass:#4fd1a1;--passbg:#14342a;--warn:#f0c14b;--warnbg:#3a3010;--fail:#ff8a7a;--failbg:#40201c}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,Segoe UI,Arial,sans-serif}}
.wrap{{max-width:980px;margin:0 auto;padding:28px 16px 60px}}
h1{{margin:0 0 4px;font-size:26px}}h2{{margin:34px 0 10px;font-size:18px}}.sub{{color:var(--muted);margin:0}}
.hero{{display:flex;flex-wrap:wrap;gap:16px;align-items:center;justify-content:space-between;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px 22px}}
.verdict{{font-size:20px;font-weight:700;padding:10px 18px;border-radius:999px}}
.verdict.pass,.b.pass{{color:var(--pass);background:var(--passbg)}}.verdict.warn,.b.warn{{color:var(--warn);background:var(--warnbg)}}.verdict.fail,.b.fail{{color:var(--fail);background:var(--failbg)}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:14px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}}.card b{{display:block;font-size:26px}}.card span{{color:var(--muted);font-size:13px}}
table{{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}}
th,td{{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}}th{{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}}
tr:last-child td{{border-bottom:0}}.b{{display:inline-block;padding:2px 10px;border-radius:999px;font-size:13px;font-weight:600;white-space:nowrap}}
.note{{color:var(--muted);font-size:14px}}code{{background:var(--bg);padding:1px 5px;border-radius:4px}}
@media(max-width:640px){{table,thead,tbody,tr,td,th{{display:block}}thead{{display:none}}tr{{border-bottom:1px solid var(--line);padding:8px 0}}td{{border:0;padding:3px 12px}}}}
</style></head><body><div class="wrap">
<div class="hero"><div><h1>{htmllib.escape(rep['idea'][:1].upper() + rep['idea'][1:])}</h1>
<p class="sub">Test report for <code>apps/{htmllib.escape(rep['app'])}/app.html</code> · {rep['created']} · {rep['file_kb']} KB</p></div>
<div class="verdict {vclass}">{rep['verdict']}</div></div>
<div class="cards">
<div class="card"><b>{s['tests_passed']}/{s['tests_total']}</b><span>functional tests passed</span></div>
<div class="card"><b>{s['failures']}</b><span>failures</span></div>
<div class="card"><b>{s['warnings']}</b><span>warnings</span></div>
<div class="card"><b>{len(rep['quality'])}</b><span>quality checks</span></div></div>
<h2>Functional tests</h2>{gen_note}
<table><thead><tr><th>Result</th><th>Test</th><th>What it checks</th><th>Details</th></tr></thead><tbody>
{rows(rep['functional'], ['name', 'what', 'detail'])}</tbody></table>
<h2>Quality checks</h2>
<table><thead><tr><th>Result</th><th>Check</th><th>Details</th></tr></thead><tbody>
{rows(rep['quality'], ['name', 'detail'])}</tbody></table>
<h2>Basic code scan</h2><p class="note">A quick pattern scan of the page's code. It is not a full security scanner.</p>
<table><thead><tr><th>Result</th><th>Finding</th><th>Where</th></tr></thead><tbody>
{rows(rep['code'], ['name', 'detail'])}</tbody></table>
<p class="note" style="margin-top:28px">Generated by TITAN. This report only tests the app. It does not change it.</p>
</div></body></html>"""
    path.write_text(page, encoding="utf-8")


def resolve(name):
    if name:
        for c in (APPS / name,):
            if (c / "app.html").exists():
                return c
        sys.exit(f"No app called '{name}'. Apps: " + ", ".join(sorted(p.parent.name for p in APPS.glob('*/app.html'))))
    found = list(APPS.glob("*/app.html"))
    if not found:
        sys.exit('No apps yet. Build one first: python titan.py build "attendance calculator"')
    return max(found, key=lambda p: p.stat().st_mtime).parent


def report_one(d: Path) -> dict:
    print(f"Testing {d.name} ...")
    rep = build_report(d)
    (d / "report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    write_html(rep, d / "report.html")
    s = rep["summary"]
    print(f"  {rep['verdict']}: {s['tests_passed']}/{s['tests_total']} tests passed, "
          f"{s['failures']} failure(s), {s['warnings']} warning(s)  ->  apps/{d.name}/report.html")
    return rep


def main():
    ap = argparse.ArgumentParser(description="Test a TITAN app and write a report.")
    ap.add_argument("app", nargs="?")
    ap.add_argument("--all", action="store_true", help="report on every app")
    args = ap.parse_args()
    if args.all:
        reps = [report_one(p.parent) for p in sorted(APPS.glob("*/app.html"))]
        print("\n%-22s %-20s %s" % ("APP", "VERDICT", "TESTS"))
        for r in reps:
            print("%-22s %-20s %d/%d" % (r["app"], r["verdict"], r["summary"]["tests_passed"], r["summary"]["tests_total"]))
        sys.exit(0 if all(r["verdict"] != "FAIL" for r in reps) else 1)
    rep = report_one(resolve(args.app))
    sys.exit(0 if rep["verdict"] != "FAIL" else 1)


if __name__ == "__main__":
    main()