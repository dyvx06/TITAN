import pytest


def test_initial_state(page, numbers):
    """Check that total calories defaults to 0 on initial page load."""
    result_text = page.locator("#result").inner_text()
    vals = numbers(result_text)
    assert len(vals) == 1
    assert vals[0] == pytest.approx(0, abs=0.01)


def test_calculate_standard_meal(page, numbers):
    """Check total calories calculation for standard protein, carbs, and fat values."""
    page.fill("#protein", "100")
    page.fill("#carbs", "150")
    page.fill("#fat", "50")
    page.click("#calculate")

    result_text = page.locator("#result").inner_text()
    vals = numbers(result_text)
    assert len(vals) == 1
    assert vals[0] == pytest.approx(1450, abs=0.01)


def test_calculate_single_macro_fat(page, numbers):
    """Check that total calories calculation works when entering fat only."""
    page.fill("#fat", "20")
    page.click("#calculate")

    result_text = page.locator("#result").inner_text()
    vals = numbers(result_text)
    assert len(vals) == 1
    assert vals[0] == pytest.approx(180, abs=0.01)


def test_calculate_example_values(page, numbers):
    """Check calculation using specific protein, carbs, and fat combination."""
    page.fill("#protein", "150")
    page.fill("#carbs", "200")
    page.fill("#fat", "70")
    page.click("#calculate")

    result_text = page.locator("#result").inner_text()
    vals = numbers(result_text)
    assert len(vals) == 1
    assert vals[0] == pytest.approx(2030, abs=0.01)


def test_recalculate_after_clearing_inputs(page, numbers):
    """Check that clearing inputs and recalculating resets total calories to 0."""
    page.fill("#protein", "50")
    page.click("#calculate")

    page.fill("#protein", "")
    page.click("#calculate")

    result_text = page.locator("#result").inner_text()
    vals = numbers(result_text)
    assert len(vals) == 1
    assert vals[0] == pytest.approx(0, abs=0.01)