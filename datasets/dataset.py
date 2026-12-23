"""
Dataset generator v2 for the TITAN testing model.

Fixes compared with v1:
  - about 100 different apps (48 ideas x 2 variants)
  - every app uses a DIFFERENT id naming style and page layout, so the model must read the page
  - the model input starts with a list of the page's real elements
  - exactly 4 tests per app, so the model learns when to stop
  - the same error message everywhere: "Please enter valid values"
  - a test is only kept if every selector exists in the page AND all tests pass in a real browser

Needs make_dataset.py in the same folder.
Run all:        python make_dataset_v2.py
Run some only:  python make_dataset_v2.py 21 22 23     (adds to the existing file)
"""
import json, re, sys, time
from pathlib import Path
from make_dataset import MODEL, PAUSE, QuotaExhausted, strip_fences, parse_reply, run_tests

OUT = Path("dataset_v2")
ATTEMPTS = 2
VARIANTS = 2

IDEAS = [
    "marks percentage calculator: marks obtained and total marks, shows percentage",
    "attendance percentage calculator: classes attended and total classes",
    "GPA calculator: two subjects, each with grade point (0-10) and credits, shows weighted GPA",
    "tip splitter: bill, tip percentage and number of people, shows amount per person",
    "discount calculator: original price and discount percentage, shows final price",
    "simple interest calculator: principal, rate percent and years",
    "compound interest calculator: principal, rate percent and years, yearly compounding, rounded to 2 decimals",
    "EMI calculator: loan amount, yearly rate percent and months, shows monthly EMI rounded to 2 decimals",
    "GST calculator: price and GST percent, shows total price",
    "net salary calculator: gross salary and tax percent, shows salary after tax",
    "average of three numbers",
    "BMI calculator: weight in kg and height in cm, one decimal",
    "kilometre to metre converter",
    "Celsius to Fahrenheit converter",
    "USD to INR converter at a fixed rate of 1 USD = 80 INR",
    "kilogram to gram converter",
    "hours to minutes converter",
    "inch to centimetre converter at 1 inch = 2.54 cm",
    "rectangle area calculator: length and width",
    "circle area calculator: radius, use 3.14, two decimals",
    "triangle area calculator: base and height",
    "rectangle perimeter calculator: length and width",
    "box volume calculator: length, width and height",
    "hypotenuse calculator: two sides of a right triangle, two decimals",
    "word counter: type text, shows number of words",
    "character counter: type text, shows number of characters",
    "leap year checker: enter a year, shows Leap year or Not a leap year",
    "even or odd checker: enter a whole number",
    "password length checker: Weak if shorter than 8 characters, otherwise Strong",
    "palindrome checker: enter a word, shows Palindrome or Not a palindrome",
    "vowel counter: enter text, shows number of vowels",
    "text reverser: enter text, shows it reversed",
    "uppercase converter: enter text, shows it in capital letters",
    "to-do list: add a task, delete a task, shows how many tasks are left",
    "expense tracker: add an expense amount, shows running total",
    "counter app with increase, decrease and reset buttons, shows count",
    "shopping cart total: add item prices one by one, shows the total",
    "one-question quiz: question 'Capital of France?', user types answer, shows Correct or Wrong",
    "grade assigner: marks out of 100 give A (90+), B (80+), C (70+), otherwise F",
    "voting eligibility: enter age, shows Eligible if 18 or more, otherwise Not eligible",
    "fuel cost calculator: distance, mileage (km per litre) and price per litre, shows cost",
    "speed calculator: distance and time, shows speed",
    "movie ticket total: number of tickets and price per ticket, shows total",
    "login check: username and password, shows Welcome if username is admin and password is 1234, otherwise Invalid login",
    "contact form: name and email required, shows Thank you, followed by the name",
    "days to weeks converter: shows whole weeks and leftover days",
    "minimum of two numbers: shows the smaller number",
    "square and cube calculator: enter a number, shows its square and cube",
]
ID_STYLES = ["camelCase, like totalClasses", "kebab-case, like total-classes", "snake_case, like total_classes",
             "very short, like a, b, go, out", "prefixed, like inp-total, btn-calc, out-result"]
LAYOUTS = ["a centered card", "a two-column grid", "a dark-theme page", "a simple table layout", "a compact inline form"]

PROMPT = """You are helping build a training dataset for a software-testing model.

App idea: {IDEA}
Id naming style: {STYLE}
Page layout: {LAYOUT}

TASK 1. Write ONE complete, simple, minimal HTML file for this app.
HTML, CSS and JavaScript in the same file. No external libraries, no network requests, no alert() or prompt().
Every input, select, button and result element MUST have a unique id that follows the id naming style above. Choose ids that fit THIS app.
The answer must appear as text inside an element with an id, after the user clicks the button.
When the input is empty or invalid, the result element must show exactly: Please enter valid values

TASK 2. Write EXACTLY 4 test cases, in this order:
1. a normal case
2. a case with different numbers or text
3. an edge case with a correct result (for example zero, a boundary or a large value)
4. an empty or invalid input case that expects: Please enter valid values
Work out every expected value yourself from the real-world rule. Do NOT copy values from your own code.
Use only the actions fill, click, select. Selectors must be "#id" using ids that exist in YOUR html.
"expect.contains" is a short piece of text that must appear in the result element.

Format example (the ids below are placeholders, use your own ids):
{"tests": [{"name": "normal case", "steps": [{"action": "fill", "selector": "#INPUT_ID", "value": "30"}, {"action": "click", "selector": "#BUTTON_ID"}], "expect": {"selector": "#RESULT_ID", "contains": "75"}}]}

Reply in exactly this layout and nothing else:
=====HTML=====
(the HTML file)
=====TESTS=====
(the JSON)
"""

def element_list(html):
    rows = []
    for tag, eid in re.findall(r"<(\w+)\b[^>]*?\bid\s*=\s*[\"']([^\"']+)[\"']", html):
        tag = tag.lower()
        kind = tag if tag in ("input", "button", "select", "textarea") else "display"
        rows.append("- #%s (%s)" % (eid, kind))
    return rows

def build_input(html):
    """Exactly what the model sees: the list of real elements, then the HTML."""
    return "Elements:\n" + "\n".join(element_list(html)) + "\n\nHTML:\n" + html

def check_selectors(html, tests):
    ids = set(re.findall(r"\bid\s*=\s*[\"']([^\"']+)[\"']", html))
    for t in tests:
        sels = [s["selector"] for s in t["steps"]] + [t["expect"]["selector"]]
        for s in sels:
            if not s.startswith("#") or s[1:] not in ids:
                raise ValueError("selector %s is not in the page" % s)

def ask(client, idea, style, layout):
    prompt = PROMPT.replace("{IDEA}", idea).replace("{STYLE}", style).replace("{LAYOUT}", layout)
    for wait in (65, 65, 65, None):
        try:
            return client.models.generate_content(model=MODEL, contents=prompt).text
        except Exception as e:
            if "429" not in str(e) and "RESOURCE_EXHAUSTED" not in str(e): raise
            if wait is None: raise QuotaExhausted(str(e).splitlines()[0][:120])
            print("   rate limit hit, waiting %d seconds..." % wait); time.sleep(wait)

def process_reply(reply, path):
    html, tests = parse_reply(reply)
    if len(tests) != 4: raise ValueError("expected 4 tests, got %d" % len(tests))
    check_selectors(html, tests)
    Path(path).write_text(html, encoding="utf-8")
    ok, details = run_tests(path, tests)
    return ok, details, html, tests

def main():
    from google import genai
    client = genai.Client()
    (OUT / "apps").mkdir(parents=True, exist_ok=True)
    total = len(IDEAS) * VARIANTS
    picked = [int(a) for a in sys.argv[1:]]
    numbers = picked or list(range(1, total + 1))
    kept, lines = 0, []
    with open(OUT / "dataset.jsonl", "a" if picked else "w", encoding="utf-8") as data:
        for i in numbers:
            idea = IDEAS[(i - 1) % len(IDEAS)]
            style, layout = ID_STYLES[i % len(ID_STYLES)], LAYOUTS[(i // 2) % len(LAYOUTS)]
            status, stop = "FAILED", False
            for attempt in range(1, ATTEMPTS + 1):
                try:
                    reply = ask(client, idea, style, layout)
                    ok, details, html, tests = process_reply(reply, OUT / "apps" / ("%03d.html" % i))
                    if ok:
                        row = {"instruction": "Write test cases for this web app as JSON.",
                               "input": build_input(html), "output": json.dumps({"tests": tests})}
                        data.write(json.dumps(row) + "\n"); data.flush()
                        kept += 1; status = "KEPT (attempt %d)" % attempt; break
                    status = "tests failed: " + "; ".join(w for _, o, w in details if not o)[:150]
                except QuotaExhausted as e:
                    status, stop = "STOPPED, quota used up: " + str(e), True; break
                except Exception as e:
                    status = "error: " + str(e).splitlines()[0][:150]
                time.sleep(PAUSE)
            line = "%03d %s -> %s" % (i, idea.split(":")[0], status)
            print(line); lines.append(line)
            if stop:
                left = [n for n in numbers if n >= i]
                print("Free quota used up. Continue later with:  python make_dataset_v2.py " + " ".join(map(str, left)))
                break
            time.sleep(PAUSE)
    summary = "Kept %d of %d this run." % (kept, len(numbers))
    with open(OUT / "report.txt", "a" if picked else "w", encoding="utf-8") as r:
        r.write("\n".join(lines + ["", summary, ""]))
    print(summary)

if __name__ == "__main__":
    main()