"""Tests for running agent-browser commands."""

import json
from types import SimpleNamespace

import pytest

from newsapp.AgentBrowser import browser
from newsapp.AgentBrowser.browser import (
    BrowserError,
    open_browser_session,
    run_browser_command,
    run_javascript,
)


def completed_response(success, data=None, error=None):
    """Build a fake subprocess result with agent-browser's JSON output."""
    output = json.dumps({"success": success, "data": data, "error": error})
    return SimpleNamespace(stdout=output, stderr="")


def test_run_browser_command_uses_our_session_and_returns_data(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return completed_response(True, {"value": 42})

    monkeypatch.setattr(browser.subprocess, "run", fake_run)

    data = run_browser_command("eval", "--stdin", stdin="1 + 1")

    assert data == {"value": 42}
    command, options = calls[0]
    assert command == [
        "agent-browser",
        "--session",
        "newsapp-digest",
        "--json",
        "eval",
        "--stdin",
    ]
    assert options["input"] == "1 + 1"


def test_run_javascript_returns_eval_result(monkeypatch):
    monkeypatch.setattr(
        browser,
        "run_browser_command",
        lambda *args, **kwargs: {"result": [1, 2, 3]},
    )

    assert run_javascript("script") == [1, 2, 3]


def test_run_browser_command_raises_error_from_agent_browser(monkeypatch):
    monkeypatch.setattr(
        browser.subprocess,
        "run",
        lambda *args, **kwargs: completed_response(False, error="Wait timed out"),
    )

    with pytest.raises(BrowserError, match="Wait timed out"):
        run_browser_command("wait", "main")


def test_run_browser_command_raises_when_output_is_not_json(monkeypatch):
    monkeypatch.setattr(
        browser.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout="", stderr="boom"),
    )

    with pytest.raises(BrowserError, match="boom"):
        run_browser_command("open", "https://example.com")


def test_open_browser_session_closes_even_after_an_error(monkeypatch):
    commands = []
    monkeypatch.setattr(
        browser,
        "run_browser_command",
        lambda command, *args, **kwargs: commands.append(command),
    )

    with pytest.raises(RuntimeError):
        with open_browser_session():
            raise RuntimeError("failed")

    assert commands == ["close"]
