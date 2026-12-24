"""Finds article links by opening each news section page in Chrome."""

from urllib.parse import urlparse, urlunparse

from newsapp.AgentBrowser.browser import run_browser_command, run_javascript
from newsapp.config import (
    MAIN_CONTENT_WAIT_TIMEOUT_MS,
    MAX_CANDIDATES_PER_SECTION,
    SECTION_SETTLE_MS,
    SITE_RULES,
)
from newsapp.models import ArticleLink, Section

# This JavaScript runs inside the loaded section page. It reads every link's
# address and visible text so Python can decide which ones are article links.
READ_ANCHORS_SCRIPT = r"""() => [...document.querySelectorAll('a[href]')].map(link => ({
  href: link.href.split('?')[0],
  text: (link.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 300)
}))"""


def canonicalize_url(url: str) -> str:
    """Remove query text, fragments, 'www.', and trailing slashes so one article has one URL."""
    parts = urlparse(url)
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/")
    return urlunparse((parts.scheme.lower(), host, path, "", "", ""))


def discover_section_links(section: Section) -> list[ArticleLink]:
    """Open one section page and collect its first distinct article links."""
    run_browser_command("open", section.url)
    run_browser_command(
        "wait",
        "main",
        "--timeout",
        str(MAIN_CONTENT_WAIT_TIMEOUT_MS),
    )
    run_browser_command("wait", str(SECTION_SETTLE_MS))

    anchors = run_javascript(f"({READ_ANCHORS_SCRIPT})()")
    rules = SITE_RULES[section.site]

    links = []
    seen_urls = set()
    for anchor in anchors:
        link_path = urlparse(anchor["href"]).path
        title = anchor["text"].strip()
        if not rules.article_path_pattern.match(link_path) or not title:
            continue

        url = canonicalize_url(anchor["href"])
        if url in seen_urls:
            continue

        seen_urls.add(url)
        links.append(ArticleLink(url=url, title=title, section=section))
        if len(links) == MAX_CANDIDATES_PER_SECTION:
            break

    return links


def remove_duplicate_links(
    links_by_section: dict[Section, list[ArticleLink]],
) -> dict[Section, list[ArticleLink]]:
    """Keep each article URL only in the first section where it was found."""
    seen_urls = set()
    unique_by_section = {}
    for section, links in links_by_section.items():
        unique_links = []
        for link in links:
            if link.url in seen_urls:
                continue
            seen_urls.add(link.url)
            unique_links.append(link)
        unique_by_section[section] = unique_links
    return unique_by_section
