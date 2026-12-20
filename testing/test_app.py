"""TITAN's first automatic checks for the attendance calculator.

Put this file in the testing/ folder.
Run from the TITAN folder with:  pytest testing/test_app.py -v
"""
import re
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

APP_FILE = Path(__file__).resolve().parent.parent / "samples" / "app.html"

# These ids must match what the generator prompt asks Gemini to use.
ID_ATTENDED = "#attended"
ID_TOTAL = "#total"
ID_BUTTON = "#calculate"
ID_RESULT = "#result"


@pytest.fixture()
def page():
    """Open the app in a real (headless) browser and record console errors."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.console_errors = []
        page.on("pageerror", lambda err: page.console_errors.append(str(err)))
        page.on(
            "console",
            lambda msg: page.console_errors.append(msg.text)
            if msg.type == "error"
            else None,
        )
        page.goto(APP_FILE.as_uri())
        yield page
        browser.close()


def test_1_page_loads(page):
    """Check 1: the page opens and is not blank."""
    assert len(page.inner_text("body").strip()) > 0


def test_2_no_console_errors(page):
    """Check 2: the browser console shows no JavaScript errors."""
    assert page.console_errors == []


def test_3_math_is_correct(page):
    """Check 3: 30 of 40 classes attended must show 75%."""
    page.fill(ID_ATTENDED, "30")
    page.fill(ID_TOTAL, "40")
    page.click(ID_BUTTON)
    result = page.inner_text(ID_RESULT)
    # Accepts "75%", "75.0%", "75.00%" and "Attendance: 75.00%",
    # but rejects "0.75" and "0.75%" (the planted demo bug).
    assert re.search(r"(?<![\d.])75(\.0+)?\s*%", result), (
        f"expected 75%, got {result!r}"
    )