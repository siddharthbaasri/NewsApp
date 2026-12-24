"""Data objects used throughout NewsApp: sections, site rules, and articles."""

from dataclasses import dataclass
from datetime import datetime
import re


@dataclass(frozen=True)
class SiteRules:
    """Browser details that are specific to one news website."""

    body_selector: str
    article_path_pattern: re.Pattern[str]


@dataclass(frozen=True)
class Section:
    """One news section to check, such as TechCrunch's Artificial Intelligence page."""

    source: str
    category: str
    site: str
    url: str

    @property
    def label(self) -> str:
        """Return a short name for the section, used in the digest email."""
        return f"{self.source} - {self.category}"


@dataclass(frozen=True)
class ArticleLink:
    """A link found on a section page, before we open the article itself."""

    url: str
    title: str
    section: Section


@dataclass
class Article:
    """An article after we have opened its page and read its content."""

    title: str
    url: str
    section: Section
    author: str = ""
    published_at: datetime | None = None
    description: str = ""
    body_text: str = ""


@dataclass
class Summary:
    """A short summary of one article, made by Groq or by the fallback helper."""

    bullets: list[str]
    why_it_matters: str
    is_fallback: bool = False
