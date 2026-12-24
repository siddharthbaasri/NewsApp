"""Filters recent articles for the digest."""

from datetime import datetime, timedelta

from newsapp.config import RECENCY_WINDOW_HOURS
from newsapp.models import Article, Section


def is_within_recency_window(article: Article, now: datetime) -> bool:
    """Return True when the article was published within the last 48 hours."""
    if article.published_at is None:
        return False
    age = now - article.published_at
    return timedelta(0) <= age <= timedelta(hours=RECENCY_WINDOW_HOURS)


def find_recent_articles_by_section(
    articles_by_section: dict[Section, list[Article]],
    now: datetime,
) -> dict[Section, list[Article]]:
    """Keep recent articles for each section, sorted from newest to oldest."""
    recent_by_section = {}
    for section, articles in articles_by_section.items():
        recent_articles = [
            article for article in articles if is_within_recency_window(article, now)
        ]
        recent_articles.sort(
            key=lambda article: article.published_at or now,
            reverse=True,
        )
        recent_by_section[section] = recent_articles
    return recent_by_section
