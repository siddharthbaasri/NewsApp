"""Opens article pages and extracts their details and cleaned body text."""

from datetime import datetime, timezone
import html
import json

from newsapp.AgentBrowser.browser import BrowserError, run_browser_command, run_javascript
from newsapp.config import BODY_WAIT_TIMEOUT_MS, SITE_RULES
from newsapp.models import Article, ArticleLink

# This JavaScript runs inside a loaded article page. It reads the article's
# metadata from its JSON-LD block, then copies the body, removes ads and
# images from the copy, and flattens the remaining text into one clean string.
EXTRACT_ARTICLE_SCRIPT = r"""(bodySelector) => {
  const ARTICLE_TYPES = ['NewsArticle', 'Article', 'ReportageNewsArticle'];
  const BLOCK_TAGS = new Set([
    'P', 'DIV', 'SECTION', 'ARTICLE', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6',
    'UL', 'OL', 'LI', 'TABLE', 'TR', 'TD', 'TH', 'BLOCKQUOTE', 'PRE', 'FIGCAPTION'
  ]);

  function isArticleNode(node) {
    if (!node) return false;
    const nodeType = node['@type'];
    if (Array.isArray(nodeType)) {
      return nodeType.some(type => ARTICLE_TYPES.includes(type));
    }
    return ARTICLE_TYPES.includes(nodeType);
  }

  function findArticleMetadata() {
    for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
      try {
        const parsed = JSON.parse(script.textContent);
        const nodes = Array.isArray(parsed) ? parsed : (parsed['@graph'] || [parsed]);
        const match = nodes.find(isArticleNode);
        if (match) return match;
      } catch (error) {
        // Ignore a broken JSON-LD block and keep checking the others.
      }
    }
    return {};
  }

  function joinAuthorNames(author) {
    if (!author) return '';
    if (Array.isArray(author)) {
      return author.map(person => person.name).filter(Boolean).join(', ');
    }
    return author.name || '';
  }

  function collectBodyText(node) {
    if (node.nodeType === Node.TEXT_NODE) {
      return node.nodeValue || '';
    }
    if (node.nodeType !== Node.ELEMENT_NODE) {
      return '';
    }
    if (node.tagName === 'BR') {
      return '\n';
    }

    let text = '';
    for (const child of node.childNodes) {
      text += collectBodyText(child);
    }

    // Block elements get line breaks around them so paragraphs, list items,
    // and table cells do not run into each other when spaces are collapsed.
    return BLOCK_TAGS.has(node.tagName) ? '\n' + text + '\n' : text;
  }

  const metadata = findArticleMetadata();
  const bodyElement = document.querySelector(bodySelector);
  let bodyText = '';

  if (bodyElement) {
    // Clean a copy of the body so we never change the page itself.
    const cleanBody = bodyElement.cloneNode(true);
    cleanBody.querySelectorAll(
      '.ad-unit, .vb-ad-slot, [class*="ad-slot"], [id*="google_ads"], ' +
      'script, style, noscript, figure, picture, svg, iframe'
    ).forEach(element => element.remove());
    bodyText = collectBodyText(cleanBody).replace(/\s+/g, ' ').trim();
  }

  const heading = document.querySelector('h1');
  const descriptionTag = document.querySelector('meta[name="description"]');
  const authorTag = document.querySelector('meta[name="author"]');

  return {
    headline: metadata.headline || (heading ? heading.innerText.trim() : ''),
    author: joinAuthorNames(metadata.author) || (authorTag ? authorTag.content : ''),
    publishedAt: metadata.datePublished || '',
    description: metadata.description || (descriptionTag ? descriptionTag.content : ''),
    bodyText: bodyText,
  };
}"""


def extract_article(link: ArticleLink) -> Article:
    """Open one article page and read its metadata and full body text."""
    rules = SITE_RULES[link.section.site]
    run_browser_command("open", link.url)

    try:
        run_browser_command(
            "wait",
            rules.body_selector,
            "--state",
            "attached",
            "--timeout",
            str(BODY_WAIT_TIMEOUT_MS),
        )
    except BrowserError:
        pass  # The page may still have a headline and description to use.

    script = f"({EXTRACT_ARTICLE_SCRIPT})({json.dumps(rules.body_selector)})"
    details = run_javascript(script)
    headline = decode_html_entities(details["headline"])
    return Article(
        title=headline or link.title,
        url=link.url,
        section=link.section,
        author=decode_html_entities(details["author"]),
        published_at=parse_publication_date(details["publishedAt"]),
        description=decode_html_entities(details["description"]),
        body_text=details["bodyText"],
    )


def create_fallback_article(link: ArticleLink) -> Article:
    """Create a simple fallback article when its page cannot be loaded or read."""
    return Article(title=link.title, url=link.url, section=link.section)


def decode_html_entities(value: str) -> str:
    """Turn encoded characters such as '&amp;' or '&#8217;' back into normal text."""
    return html.unescape(value).strip()


def parse_publication_date(value: str) -> datetime | None:
    """Turn an ISO date string from JSON-LD into a UTC datetime, or None if unreadable."""
    if not value:
        return None
    try:
        published_at = datetime.fromisoformat(value.strip())
    except ValueError:
        return None

    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    return published_at.astimezone(timezone.utc)
