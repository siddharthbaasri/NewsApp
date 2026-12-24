"""Runs agent-browser commands in one isolated browser session."""

import json
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager

SESSION_NAME = "newsapp-digest"


class BrowserError(Exception):
    """Raised when an agent-browser command fails."""


def run_browser_command(command: str, *args: str, stdin: str | None = None):
    """Run one agent-browser command and return its data as JSON."""
    full_command = [
        "agent-browser",
        "--session",
        SESSION_NAME,
        "--json",
        command,
        *args,
    ]
    completed = subprocess.run(
        full_command,
        input=stdin,
        capture_output=True,
        text=True,
    )

    try:
        response = json.loads(completed.stdout)
    except json.JSONDecodeError:
        message = completed.stderr.strip() or completed.stdout.strip()
        raise BrowserError(message or f"agent-browser {command} failed") from None

    if not response["success"]:
        raise BrowserError(response["error"] or f"agent-browser {command} failed")
    return response["data"]


def run_javascript(script: str):
    """Run JavaScript in the current page and return its JSON result."""
    return run_browser_command("eval", "--stdin", stdin=script)["result"]


@contextmanager
def open_browser_session() -> Iterator[None]:
    """Give the digest one browser session and always close it afterwards."""
    try:
        yield
    finally:
        run_browser_command("close")
