"""Checks that apply to EVERY TITAN app, whatever its idea.

Put this file in the apps/ folder, next to conftest.py.
"""


def test_page_loads(page):
    """The page opens and is not blank."""
    assert len(page.inner_text("body").strip()) > 0, "page is blank"


def test_no_errors_on_load(page):
    """The browser console shows no JavaScript errors after loading."""
    assert page.console_errors == [], f"browser errors: {page.console_errors}"


def test_has_something_to_use(page):
    """The app has at least one button, input or link."""
    count = page.locator("button, input, select, textarea, a[href]").count()
    assert count > 0, "no interactive elements found"


def test_clicking_buttons_does_not_crash(page):
    """Clicking every visible button causes no JavaScript errors."""
    buttons = page.locator("button:visible")
    for i in range(buttons.count()):
        try:
            if buttons.nth(i).is_enabled():
                buttons.nth(i).click(timeout=2000)
        except Exception:
            continue  # a button that moved or vanished is not an app crash
    assert page.console_errors == [], f"browser errors: {page.console_errors}"