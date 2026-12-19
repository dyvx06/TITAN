"""TITAN v0 - turn a typed idea into a single-file web app.

Put this file (and llm.py) in the generator/ folder of your repo.
Run it with:  python generator/generate.py
"""
import re
import sys
import webbrowser
from pathlib import Path

# Lets "python generator/generate.py" find llm.py in the same folder.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from llm import ask  # noqa: E402

SYSTEM_PROMPT = """You are TITAN's code generator.
Create ONE self-contained HTML file (HTML + CSS + JavaScript together) for the app idea below.
Rules:
- Simple and minimal: clean layout, easy to use, no external libraries or CDN links.
- Give every input, button and result element a clear id attribute
  (for example: id="attended", id="total", id="calculate", id="result").
  TITAN's automatic tests will find elements by these ids.
- Show results in a friendly format (for example 75%, not 0.75).
- Handle empty or invalid input without crashing.
- Reply with ONLY the HTML code. No explanation, no markdown fences.

App idea:
"""


def clean_reply(text: str) -> str:
    """Remove ```html fences if the model adds them anyway."""
    match = re.search(r"```(?:html)?\s*(.*?)```", text, re.DOTALL)
    return (match.group(1) if match else text).strip()


def main() -> None:
    idea = input("What app should TITAN build? > ").strip()
    if not idea:
        print("Please type an idea, for example: attendance calculator")
        return

    print("TITAN is generating your app...")
    html = clean_reply(ask(SYSTEM_PROMPT + idea, role="generator"))

    out_dir = Path(__file__).resolve().parent.parent / "samples"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / "app.html"
    out_file.write_text(html, encoding="utf-8")

    print(f"Saved to {out_file}")
    webbrowser.open(out_file.as_uri())


if __name__ == "__main__":
    main()