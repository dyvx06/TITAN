"""Shared test setup for ANY TITAN app.

Put this file in the apps/ folder (create it next to generator/, testing/ ...).
It gives every test two ready-made helpers:
  page     - a headless browser with the current app already open
  numbers  - numbers(text) -> list of floats found in some text
The app to test is chosen by the TITAN_APP environment variable,
which titan.py sets for you.
"""
import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture()
def page():
    app_file = Path(os.environ["TITAN_APP"]) / "app.html"
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page()
        pg.console_errors = []
        pg.on("pageerror", lambda err: pg.console_errors.append(str(err)))
        pg.on(
            "console",
            lambda msg: pg.console_errors.append(msg.text)
            if msg.type == "error"
            else None,
        )
        pg.goto(app_file.as_uri())
        yield pg
        browser.close()


@pytest.fixture()
def numbers():
    def _numbers(text: str) -> list[float]:
        found = re.findall(r"-?\d[\d,]*\.?\d*", text)
        return [float(x.replace(",", "")) for x in found]

    return _numbers