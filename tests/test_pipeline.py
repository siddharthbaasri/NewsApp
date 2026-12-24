"""Offline test for the order of the digest pipeline steps."""

from contextlib import contextmanager

from newsapp.config import SUMMARY_DELAY_SECONDS
from newsapp.models import Article, Section, Summary
from newsapp.Pipeline import pipeline


SECTION = Section(
    source="TechCrunch",
    category="Security",
    site="techcrunch",
    url="https://techcrunch.com/category/security/",
)
ARTICLE = Article(
    title="Example security story",
    url="https://example.com/security-story",
    section=SECTION,
)
SUMMARY = Summary(bullets=["One.", "Two.", "Three."], why_it_matters="It matters.")


def test_run_digest_summarizes_before_emailing(monkeypatch, capsys):
    events = []
    fake_links = {SECTION: []}
    fake_articles = {SECTION: [ARTICLE]}
    fake_summaries = [SUMMARY]

    @contextmanager
    def fake_browser():
        events.append("browser opened")
        yield
        events.append("browser closed")

    def fake_collect_links(sections):
        events.append("collect links")
        return fake_links

    def fake_collect_articles(links_by_section):
        events.append("collect articles")
        return fake_articles

    def fake_recent(articles_by_section, now):
        events.append("find recent")
        return articles_by_section

    class FakeSummarizer:
        def select_articles(self, recent_by_section):
            events.append("select")
            return [ARTICLE]

        def summarize_articles(self, articles):
            events.append("summarize")
            return fake_summaries

    monkeypatch.setattr(pipeline, "open_browser_session", fake_browser)
    monkeypatch.setattr(pipeline, "collect_links", fake_collect_links)
    monkeypatch.setattr(pipeline, "remove_duplicate_links", lambda links: links)
    monkeypatch.setattr(pipeline, "collect_articles", fake_collect_articles)
    monkeypatch.setattr(pipeline, "find_recent_articles_by_section", fake_recent)
    monkeypatch.setattr(pipeline, "GroqSummarizer", FakeSummarizer)
    monkeypatch.setattr(
        pipeline.time,
        "sleep",
        lambda seconds: events.append(("wait", seconds)),
    )
    monkeypatch.setattr(
        pipeline,
        "send_digest_email",
        lambda articles, summaries: events.append("email digest"),
    )

    pipeline.run_digest()

    assert events == [
        "browser opened",
        "collect links",
        "collect articles",
        "browser closed",
        "find recent",
        "select",
        ("wait", SUMMARY_DELAY_SECONDS),
        "summarize",
        "email digest",
    ]
    assert capsys.readouterr().out == ""
