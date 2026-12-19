"""TITAN v0 - turn a typed idea into a single-file web app.

Put this file in the generator/ folder of your repo.
Run it with:  python generate.py
"""
import os
import re
import webbrowser
from pathlib import Path

from google import genai

# If you get a "model not found" error, copy the current Flash model name
# from the Google AI Studio quickstart and paste it here.
MODEL = os.environ.get("TITAN_MODEL", "gemini-3.5-flash")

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

    client = genai.Client()  # reads GEMINI_API_KEY from your environment
    print("TITAN is generating your app...")
    response = client.models.generate_content(
        model=MODEL,
        contents=SYSTEM_PROMPT + idea,
    )

    html = clean_reply(response.text)
    out_dir = Path(__file__).resolve().parent.parent / "samples"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / "app.html"
    out_file.write_text(html, encoding="utf-8")

    print(f"Saved to {out_file}")
    webbrowser.open(out_file.as_uri())


if __name__ == "__main__":
    main()