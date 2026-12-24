"""Tests for the recency filter."""

from datetime import datetime, timedelta, timezone

from newsapp.models import Article, Section
from newsapp.Pipeline.selection import find_recent_articles_by_section


def make_section(index: int) -> Section:
    """Create a small fake section that is only used in these tests."""
    return Section(
        source="TestSource",
        category=f"Category {index}",
        site="techcrunch",
        url=f"https://example.com/category-{index}",
    )


def make_article(
    section: Section,
    title: str,
    published_at: datetime | None,
) -> Article:
    """Create a small fake article that is only used in these tests."""
    slug = title.lower().replace(" ", "-")
    return Article(
        title=title,
        url=f"https://example.com/{slug}",
        section=section,
        published_at=published_at,
    )


def test_find_recent_articles_filters_by_recency_and_sorts_newest_first():
    now = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    section = make_section(0)
    older_recent = make_article(section, "Older recent", now - timedelta(hours=47))
    newer_recent = make_article(section, "Newer recent", now - timedelta(hours=1))
    too_old = make_article(section, "Too old", now - timedelta(hours=49))
    undated = make_article(section, "Undated", None)

    recent = find_recent_articles_by_section(
        {section: [older_recent, too_old, newer_recent, undated]},
        now,
    )

    assert recent[section] == [newer_recent, older_recent]
