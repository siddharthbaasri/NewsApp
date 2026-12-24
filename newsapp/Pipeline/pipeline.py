"""Runs the digest: find article links, read, summarize, and email them."""

import time
from datetime import datetime, timezone

from newsapp.AgentBrowser.browser import BrowserError, open_browser_session
from newsapp.AgentBrowser.discovery import discover_section_links, remove_duplicate_links
from newsapp.AgentBrowser.extractor import create_fallback_article, extract_article
from newsapp.config import SECTIONS, SUMMARY_DELAY_SECONDS
from newsapp.Email.emailer import send_digest_email
from newsapp.Model.summarizer import GroqSummarizer
from newsapp.models import Article, ArticleLink, Section
from newsapp.Pipeline.selection import find_recent_articles_by_section


def collect_links(sections: list[Section]) -> dict[Section, list[ArticleLink]]:
    """Fetch candidate links from every section page, skipping a section if it fails."""
    links_by_section = {}
    for section in sections:
        try:
            links = discover_section_links(section)
        except BrowserError:
            links = []
        links_by_section[section] = links
    return links_by_section


def collect_articles(
    links_by_section: dict[Section, list[ArticleLink]],
) -> dict[Section, list[Article]]:
    """Open every candidate link and extract its article, with fallbacks."""
    articles_by_section = {}
    for section, links in links_by_section.items():
        articles = []
        for link in links:
            try:
                article = extract_article(link)
            except BrowserError:
                article = create_fallback_article(link)
            articles.append(article)

        articles_by_section[section] = articles

    return articles_by_section


def run_digest() -> None:
    """Fetch articles, select and summarize the digest, and email it."""
    started_at = datetime.now(timezone.utc)

    with open_browser_session():
        links_by_section = collect_links(SECTIONS)
        links_by_section = remove_duplicate_links(links_by_section)
        articles_by_section = collect_articles(links_by_section)

    recent_by_section = find_recent_articles_by_section(articles_by_section, started_at)

    # Groq calls happen after the browser is closed, so the browser is not kept
    # open while we wait between requests.
    groq_model = GroqSummarizer()
    selected_articles = groq_model.select_articles(recent_by_section)
    if selected_articles:
        time.sleep(SUMMARY_DELAY_SECONDS)
    summaries = groq_model.summarize_articles(selected_articles)
    send_digest_email(selected_articles, summaries)
