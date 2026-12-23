"""
Make a small training dataset for the TITAN testing model.

For each app idea:
  1. Ask Gemini for a small HTML app AND test cases (one reply).
  2. Run the tests in a real browser with Playwright.
  3. Keep the example only if every test passes and the page has no errors.

Setup (once):
  pip install -U google-genai playwright
  playwright install chromium
  set the GEMINI_API_KEY environment variable
Run:
  python make_dataset.py
Output (in the dataset/ folder):
  apps/NN.html      the generated apps that passed
  dataset.jsonl     one training example per line
  report.txt        what passed and what failed
"""
import json, os, re, sys, time
from pathlib import Path

MODEL = "gemini-3.5-flash"   # copy the current name from the AI Studio quickstart if this fails
OUT = Path("dataset")
ATTEMPTS = 2                 # tries per idea
PAUSE = 5                    # seconds between Gemini calls (free-tier rate limits)

IDEAS = [
    "attendance calculator: classes attended and total classes, shows attendance percentage",
    "GPA calculator: two subjects, each with a grade point (0-10) and credits, shows weighted GPA",
    "marks percentage calculator: marks obtained and total marks, shows percentage",
    "tip splitter: bill amount, tip percentage and number of people, shows amount per person",
    "kilometre to metre converter: enter kilometres, shows metres",
    "BMI calculator: weight in kg and height in cm, shows BMI to one decimal place",
    "days between two dates: two date inputs, shows the number of days between them",
    "discount calculator: original price and discount percentage, shows final price",
    "EMI loan calculator: loan amount, yearly interest rate percent and months, shows monthly EMI",
    "to-do list: add a task, delete a task, shows how many tasks are left",
    "expense tracker: add an expense amount, shows the running total",
    "simple interest calculator: principal, rate percent and years, shows simple interest",
    "Celsius to Fahrenheit converter: enter Celsius, shows Fahrenheit",
    "average marks calculator: marks in three subjects, shows the average",
    "area calculator: choose rectangle or circle, enter sizes, shows the area",
    "currency converter with a fixed rate of 1 USD = 80 INR: enter USD, shows INR",
    "word counter: type text, shows the number of words",
    "leap year checker: enter a year, shows whether it is a leap year",
    "password length checker: enter a password, shows Weak if shorter than 8 characters, otherwise Strong",
    "counter app: increase, decrease and reset buttons, shows the current count",
]

PROMPT = """You are helping build a training dataset for a software-testing model.

App idea: {idea}

TASK 1. Write ONE complete, simple, minimal HTML file for this app.
HTML, CSS and JavaScript must all be in the same file. No external libraries, no network requests, no alert() or prompt().
Every input, select, button and result element MUST have a unique id (for example id="attended", id="calculate", id="result").
The answer must appear as text inside an element with an id after the user clicks the button.
If the input is invalid (empty, zero where division happens), show a short clear message in the result element.

TASK 2. Write 4 to 6 test cases for that app.
Work out every expected value yourself from the real-world rule (for example percentage = attended / total * 100). Do NOT copy values from your own code.
Include one normal case, one edge or invalid-input case, and one case with different numbers.
Use only these step actions: fill, click, select. Use only id selectors like "#result".
"expect.contains" is a short piece of text that must appear in the result element (for example "75").

Test format (JSON only):
{{"tests": [
  {{"name": "75 percent case",
    "steps": [
      {{"action": "fill", "selector": "#attended", "value": "30"}},
      {{"action": "fill", "selector": "#total", "value": "40"}},
      {{"action": "click", "selector": "#calculate"}}
    ],
    "expect": {{"selector": "#result", "contains": "75"}}}}
]}}

Reply in exactly this layout and nothing else:
=====HTML=====
(the HTML file)
=====TESTS=====
(the JSON)
"""

def strip_fences(text):
    text = text.strip()
    text = re.sub(r"^```[a-zA-Z]*\n", "", text)
    return re.sub(r"\n```$", "", text).strip()

def parse_reply(reply):
    if "=====HTML=====" not in reply or "=====TESTS=====" not in reply:
        raise ValueError("reply is missing the HTML or TESTS markers")
    part = reply.split("=====HTML=====", 1)[1]
    html, tests_text = part.split("=====TESTS=====", 1)
    html = strip_fences(html)
    tests = json.loads(strip_fences(tests_text))["tests"]
    if not html or not tests:
        raise ValueError("empty HTML or tests")
    return html, tests

def matches(expected, text):
    """Numbers must match as whole numbers ('75' must not match '0.75' or '175'); words match as plain text."""
    expected, text = str(expected).strip(), text
    if any(ch.isdigit() for ch in expected):
        return re.search(r"(?<![\w.])" + re.escape(expected) + r"(?!\w)", text) is not None
    return expected.lower() in text.lower()

def run_tests(html_path, tests):
    """Open the app in a real browser and run every test. Returns (all_ok, details)."""
    from playwright.sync_api import sync_playwright
    url = Path(html_path).resolve().as_uri()
    details, all_ok = [], True
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for t in tests:
            errors = []
            page = browser.new_page()
            page.set_default_timeout(3000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            ok, why = True, ""
            try:
                page.goto(url)
                for s in t["steps"]:
                    loc = page.locator(s["selector"]).first
                    if s["action"] == "fill":
                        loc.fill(str(s["value"]))
                    elif s["action"] == "click":
                        loc.click()
                    elif s["action"] == "select":
                        loc.select_option(str(s["value"]))
                    else:
                        raise ValueError("unknown action " + s["action"])
                target = page.locator(t["expect"]["selector"]).first
                text = target.inner_text().strip() or (target.input_value() if target.evaluate("e => 'value' in e") else "")
                if not matches(t["expect"]["contains"], text):
                    ok, why = False, "expected '%s' but page shows '%s'" % (t["expect"]["contains"], text[:80])
            except Exception as e:
                ok, why = False, str(e).splitlines()[0][:150]
            if errors:
                ok, why = False, (why + " | " if why else "") + "page error: " + errors[0][:100]
            page.close()
            details.append((t.get("name", "?"), ok, why))
            all_ok = all_ok and ok
        browser.close()
    return all_ok, details

def process_reply(reply, html_path):
    html, tests = parse_reply(reply)
    Path(html_path).write_text(html, encoding="utf-8")
    ok, details = run_tests(html_path, tests)
    return ok, details, html, tests

class QuotaExhausted(Exception):
    pass

def ask(client, idea, waits=(65, 65, 65)):
    """Call Gemini. On a 429 rate-limit error, wait and retry; give up if the quota stays empty."""
    for wait in list(waits) + [None]:
        try:
            return client.models.generate_content(model=MODEL, contents=PROMPT.format(idea=idea)).text
        except Exception as e:
            if "429" not in str(e) and "RESOURCE_EXHAUSTED" not in str(e):
                raise
            if wait is None:
                raise QuotaExhausted(str(e).splitlines()[0][:120])
            print("   rate limit hit, waiting %d seconds..." % wait)
            time.sleep(wait)

def main():
    from google import genai
    client = genai.Client()
    (OUT / "apps").mkdir(parents=True, exist_ok=True)
    picked = [int(a) for a in sys.argv[1:]]          # e.g. python make_dataset.py 14 15 18
    numbers = picked or list(range(1, len(IDEAS) + 1))
    mode = "a" if picked else "w"                      # reruns add to the existing file
    kept, lines, stopped = 0, [], False
    with open(OUT / "dataset.jsonl", mode, encoding="utf-8") as data:
        for i in numbers:
            idea = IDEAS[i - 1]
            status = "FAILED"
            for attempt in range(1, ATTEMPTS + 1):
                try:
                    reply = ask(client, idea)
                    path = OUT / "apps" / ("%02d.html" % i)
                    ok, details, html, tests = process_reply(reply, path)
                    if ok:
                        row = {"instruction": "Write test cases for this web app as JSON.",
                               "input": html, "output": json.dumps({"tests": tests})}
                        data.write(json.dumps(row) + "\n"); data.flush()
                        kept += 1; status = "KEPT (attempt %d)" % attempt
                        break
                    status = "tests failed: " + "; ".join(w for _, o, w in details if not o)[:200]
                except QuotaExhausted as e:
                    status, stopped = "STOPPED, quota used up: " + str(e), True
                    break
                except Exception as e:
                    status = "error: " + str(e).splitlines()[0][:150]
                time.sleep(PAUSE)
            line = "%02d %s -> %s" % (i, idea.split(":")[0], status)
            print(line); lines.append(line)
            if stopped:
                left = [n for n in numbers if n >= i]
                print("The free quota is used up. Try again later with:  python make_dataset.py " + " ".join(map(str, left)))
                break
            time.sleep(PAUSE)
    summary = "Kept %d of %d examples this run." % (kept, len(numbers))
    with open(OUT / "report.txt", "a" if picked else "w", encoding="utf-8") as r:
        r.write("\n".join(lines + ["", summary, ""]))
    print(summary)

if __name__ == "__main__":
    main()