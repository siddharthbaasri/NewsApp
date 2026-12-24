"""Tests for loading the recorded sample digest fixture."""

from datetime import datetime, timedelta

from newsapp.sample_digest import load_sample_digest


def test_load_sample_digest_reads_recorded_articles_and_summaries():
    articles, summaries = load_sample_digest()

    assert len(articles) == len(summaries) == 7
    assert articles[0].title.startswith("Sam Altman proposes a new federal agency")
    assert articles[0].url.startswith("https://techcrunch.com/2026/12/23/")
    assert articles[0].section.label == "TechCrunch - Artificial Intelligence"
    assert articles[0].published_at == datetime.fromisoformat(
        "2026-12-23T14:19:00-08:00"
    )
    assert summaries[0].bullets[0].startswith("OpenAI CEO Sam Altman")
    assert summaries[0].why_it_matters.startswith("The call highlights")
    assert summaries[0].is_fallback is False

    for article in articles:
        assert article.published_at is not None
        assert article.published_at.utcoffset() == timedelta(hours=-8)
    assert all(summary.is_fallback is False for summary in summaries)
