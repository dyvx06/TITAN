"""One place for every AI call in TITAN.

Put this file in the generator/ folder (or a shared folder such as core/).
Everything else in TITAN calls ask(), never Gemini directly. When your
own trained testing model is ready, you only change the "tester" entry
in BACKENDS below.

Roles:
  "generator" - writes and repairs the app code
  "tester"    - writes tests / judges failures (dummy = Gemini for now)
"""
import os
import time
from typing import Callable

from google import genai
from google.genai import errors, types

# Models to try in order. If the first is overloaded, TITAN tries the next.
# Check the model names in Google AI Studio and edit this list if needed.
GEMINI_MODELS = [
    os.environ.get("TITAN_MODEL", "gemini-3.5-flash"),
    "gemini-3.5-flash-lite",
]
RETRIES_PER_MODEL = 3  # attempts before moving to the next model
WAIT_SECONDS = 5  # first wait; doubles after each failed attempt

_client = None


def _gemini(prompt: str) -> str:
    """Dummy backend: Gemini via the free API key, with retry and fallback."""
    global _client
    if _client is None:
        # reads GEMINI_API_KEY from the environment.
        # timeout is in milliseconds; attempts=1 turns off the library's own
        # hidden retries so that TITAN's retry loop below stays in control.
        _client = genai.Client(
            http_options=types.HttpOptions(
                timeout=90000,
                retry_options=types.HttpRetryOptions(attempts=1),
            )
        )

    last_error = None
    for model in GEMINI_MODELS:
        wait = WAIT_SECONDS
        for attempt in range(1, RETRIES_PER_MODEL + 1):
            try:
                response = _client.models.generate_content(model=model, contents=prompt)
                return response.text
            except Exception as err:  # noqa: BLE001
                last_error = err
                code = getattr(err, "code", None)
                if not isinstance(err, errors.APIError):
                    # timeouts and network hiccups: treat like a busy server
                    code = 503
                # 503 = overloaded, 504 = Google timed out, 429 = rate limit,
                # 500 = server error, 404 = bad model name
                if code == 404:
                    print(f"[TITAN] Model {model} not found, trying the next one.")
                    break
                if code not in (429, 500, 503, 504):
                    raise  # a real problem (bad key, bad request): don't hide it
                print(
                    f"[TITAN] {model} busy (error {code}), "
                    f"attempt {attempt}/{RETRIES_PER_MODEL}. Waiting {wait}s..."
                )
                time.sleep(wait)
                wait *= 2
        print(f"[TITAN] Switching away from {model}.")
    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")


def _custom_tester(prompt: str) -> str:
    """Placeholder for your own trained testing model.

    When it is ready, load it here (local model, your own server, etc.)
    and return its reply as a string.
    """
    raise NotImplementedError("Custom testing model is not connected yet.")


# Which function answers for which role. Swap "tester" later.
BACKENDS: dict[str, Callable[[str], str]] = {
    "generator": _gemini,
    "tester": _gemini,  # later: _custom_tester
}


def ask(prompt: str, role: str = "generator") -> str:
    """Send a prompt to the model assigned to this role and return its text."""
    if role not in BACKENDS:
        raise ValueError(f"Unknown role {role!r}. Use one of {list(BACKENDS)}")
    return BACKENDS[role](prompt)