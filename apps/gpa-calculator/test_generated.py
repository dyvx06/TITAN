def test_calculate_gpa_multiple_courses(page, numbers):
    """Check that adding multiple courses calculates total credits, total points, and GPA correctly."""
    page.fill("#course-name", "Math 101")
    page.select_option("#grade", "4.0")
    page.fill("#credits", "3")
    page.click("#add-course")

    page.fill("#course-name", "Physics 101")
    page.select_option("#grade", "3.0")
    page.fill("#credits", "3")
    page.click("#add-course")

    gpa = numbers(page.inner_text("#result"))[0]
    credits = numbers(page.inner_text("#total-credits"))[0]
    points = numbers(page.inner_text("#total-points"))[0]

    assert abs(gpa - 3.50) < 0.01
    assert abs(credits - 6.0) < 0.01
    assert abs(points - 21.0) < 0.01


def test_invalid_credits_shows_error(page, numbers):
    """Verify that entering zero credits displays an error message and prevents adding the course."""
    page.fill("#credits", "0")
    page.click("#add-course")

    assert page.is_visible("#error")
    assert len(page.query_selector_all("#courses-list tr")) == 0


def test_remove_course_recalculates(page, numbers):
    """Verify that removing a course updates the cumulative GPA and totals."""
    page.fill("#course-name", "Course 1")
    page.select_option("#grade", "4.0")
    page.fill("#credits", "3")
    page.click("#add-course")

    page.fill("#course-name", "Course 2")
    page.select_option("#grade", "0.0")
    page.fill("#credits", "3")
    page.click("#add-course")

    gpa_before = numbers(page.inner_text("#result"))[0]
    assert abs(gpa_before - 2.0) < 0.01

    delete_buttons = page.query_selector_all("#courses-list .btn-delete")
    delete_buttons[1].click()

    gpa_after = numbers(page.inner_text("#result"))[0]
    credits_after = numbers(page.inner_text("#total-credits"))[0]

    assert abs(gpa_after - 4.0) < 0.01
    assert abs(credits_after - 3.0) < 0.01


def test_reset_calculator(page, numbers):
    """Verify that clicking reset clears all courses and resets statistics to default zero values."""
    page.fill("#course-name", "History")
    page.select_option("#grade", "4.0")
    page.fill("#credits", "4")
    page.click("#add-course")

    page.click("#reset")

    gpa = numbers(page.inner_text("#result"))[0]
    credits = numbers(page.inner_text("#total-credits"))[0]
    points = numbers(page.inner_text("#total-points"))[0]

    assert abs(gpa - 0.0) < 0.01
    assert abs(credits - 0.0) < 0.01
    assert abs(points - 0.0) < 0.01
    assert len(page.query_selector_all("#courses-list tr")) == 0


def test_calculate_button_auto_adds_course(page, numbers):
    """Verify that clicking calculate auto-adds current form values if course list is empty."""
    page.fill("#course-name", "Biology")
    page.select_option("#grade", "3.0")
    page.fill("#credits", "4")
    page.click("#calculate")

    gpa = numbers(page.inner_text("#result"))[0]
    credits = numbers(page.inner_text("#total-credits"))[0]
    points = numbers(page.inner_text("#total-points"))[0]

    assert abs(gpa - 3.0) < 0.01
    assert abs(credits - 4.0) < 0.01
    assert abs(points - 12.0) < 0.01