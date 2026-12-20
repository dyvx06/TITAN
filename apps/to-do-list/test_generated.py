import pytest
from playwright.sync_api import Page

def test_initial_state(page: Page, numbers):
    """Checks that the app starts with zero tasks and shows the correct initial message."""
    result_text = page.locator("#result").inner_text()
    assert "No tasks added yet" in result_text

def test_add_single_task(page: Page, numbers):
    """Checks that adding a task updates the task list and total task count."""
    page.fill("#taskInput", "Buy groceries")
    page.click("#addBtn")
    
    tasks = page.locator("#taskList li")
    assert tasks.count() == 1
    assert "Buy groceries" in tasks.first.inner_text()
    
    total_count = numbers(page.locator("#result").inner_text())[0]
    assert abs(total_count - 1.0) < 0.01

def test_add_multiple_tasks_with_enter_key(page: Page, numbers):
    """Checks adding multiple tasks using the Enter key updates the count correctly."""
    page.fill("#taskInput", "Task One")
    page.press("#taskInput", "Enter")
    
    page.fill("#taskInput", "Task Two")
    page.press("#taskInput", "Enter")
    
    tasks = page.locator("#taskList li")
    assert tasks.count() == 2
    
    total_count = numbers(page.locator("#result").inner_text())[0]
    assert abs(total_count - 2.0) < 0.01

def test_delete_task(page: Page, numbers):
    """Checks that deleting a task removes it from the list and decreases the count."""
    page.fill("#taskInput", "Temporary Task")
    page.click("#addBtn")
    
    tasks = page.locator("#taskList li")
    assert tasks.count() == 1
    
    page.click(".delete-btn")
    
    assert tasks.count() == 0
    result_text = page.locator("#result").inner_text()
    assert "No tasks added yet" in result_text

def test_empty_task_ignored(page: Page, numbers):
    """Checks that submitting empty or whitespace-only input does not add a task."""
    page.fill("#taskInput", "   ")
    page.click("#addBtn")
    
    tasks = page.locator("#taskList li")
    assert tasks.count() == 0
    
    result_text = page.locator("#result").inner_text()
    assert "No tasks added yet" in result_text