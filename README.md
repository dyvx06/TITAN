# TITAN
TITAN turns a rough app idea typed in plain English into a deployed, tested and self-repairing web
app, with no manual coding by the user. For example, someone types "create an attendance
calculator" and TITAN builds, deploys and tests it, keeping the result simple and minimal so it is easy
to use.

How it works:

1. The user types a rough idea, such as "attendance calculator".

2. TITAN asks clarifying questions. If an answer is vague, it asks for a concrete, relatable one, then
shows a summary for approval.

3. An LLM generates a simple, minimal single-page web app.

4. TITAN deploys the app on localhost in a Docker container.

5. TITAN tests it: the page loads, the browser console has no errors, and the calculations are correct
(for example, 30 of 40 classes attended shows 75%).

6. If a check fails, TITAN sends the error and code back to the LLM, applies the fix, redeploys and
retests, up to about 3 attempts, then reports what went wrong
