"""Tests for reading article details such as publication dates."""

from datetime import datetime, timezone

from newsapp.AgentBrowser.extractor import decode_html_entities, parse_publication_date


def test_decode_html_entities_restores_normal_text():
    assert decode_html_entities("AT&amp;T&#8217;s outage") == "AT&T’s outage"


def test_parse_publication_date_converts_to_utc():
    parsed = parse_publication_date("2026-12-22T08:30:00-08:00")
    assert parsed == datetime(2026, 12, 22, 16, 30, tzinfo=timezone.utc)


def test_parse_publication_date_handles_missing_or_invalid_values():
    assert parse_publication_date("") is None
    assert parse_publication_date("not a date") is None
