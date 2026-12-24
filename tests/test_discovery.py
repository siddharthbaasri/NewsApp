"""Tests for finding and cleaning section-page article links."""

from newsapp.config import SECTIONS
from newsapp.AgentBrowser.discovery import canonicalize_url, remove_duplicate_links
from newsapp.models import ArticleLink


def test_canonicalize_url_removes_noise():
    url = "HTTPS://www.TechCrunch.com/2026/12/22/sample-story/?ref=home#top"
    assert canonicalize_url(url) == "https://techcrunch.com/2026/12/22/sample-story"


def test_remove_duplicate_links_keeps_first_section():
    first_section, second_section = SECTIONS[0], SECTIONS[1]
    shared_url = "https://example.com/story"
    first_link = ArticleLink(url=shared_url, title="First title", section=first_section)
    duplicate_link = ArticleLink(url=shared_url, title="Second title", section=second_section)
    other_link = ArticleLink(
        url="https://example.com/other-story",
        title="Other title",
        section=second_section,
    )

    unique = remove_duplicate_links(
        {
            first_section: [first_link],
            second_section: [duplicate_link, other_link],
        }
    )

    assert unique[first_section] == [first_link]
    assert unique[second_section] == [other_link]
