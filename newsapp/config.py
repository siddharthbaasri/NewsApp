"""Settings that control which articles Part 1 fetches and how many it shows."""

import re

from newsapp.models import Section, SiteRules


# Each website needs a different CSS selector to find the article body, and a
# different URL pattern to tell an article link apart from other links.
SITE_RULES = {
    "techcrunch": SiteRules(
        body_selector=".entry-content",
        article_path_pattern=re.compile(r"^/\d{4}/\d{2}/\d{2}/[^/]+/?$"),
    ),
    "venturebeat": SiteRules(
        body_selector=".article-body",
        article_path_pattern=re.compile(
            r"^/(technology|security|data|infrastructure|orchestration)/"
            r"[a-z0-9][a-z0-9-]+/?$"
        ),
    ),
}


# The section pages we visit, in the order they appear in the digest.
SECTIONS = [
    # TechCrunch sections
    Section(
        source="TechCrunch",
        category="Artificial Intelligence",
        site="techcrunch",
        url="https://techcrunch.com/category/artificial-intelligence/",
    ),
    Section(
        source="TechCrunch",
        category="Startups",
        site="techcrunch",
        url="https://techcrunch.com/category/startups/",
    ),
    Section(
        source="TechCrunch",
        category="Venture",
        site="techcrunch",
        url="https://techcrunch.com/category/venture/",
    ),
    Section(
        source="TechCrunch",
        category="Security",
        site="techcrunch",
        url="https://techcrunch.com/category/security/",
    ),
    Section(
        source="TechCrunch",
        category="Apps",
        site="techcrunch",
        url="https://techcrunch.com/category/apps/",
    ),
    # VentureBeat sections
    Section(
        source="VentureBeat",
        category="Orchestration",
        site="venturebeat",
        url="https://venturebeat.com/category/orchestration",
    ),
    Section(
        source="VentureBeat",
        category="Infrastructure",
        site="venturebeat",
        url="https://venturebeat.com/category/infrastructure",
    ),
    Section(
        source="VentureBeat",
        category="Data",
        site="venturebeat",
        url="https://venturebeat.com/category/data",
    ),
    Section(
        source="VentureBeat",
        category="Security",
        site="venturebeat",
        url="https://venturebeat.com/category/security",
    ),
    Section(
        source="VentureBeat",
        category="Technology",
        site="venturebeat",
        url="https://venturebeat.com/category/technology",
    ),
]


# How many articles we look at, and how many we keep for the daily digest.
MAX_CANDIDATES_PER_SECTION = 8
MAX_ARTICLES_TOTAL = 12
RECENCY_WINDOW_HOURS = 48

# Browser timing settings, measured in milliseconds (1,000 ms = 1 second).
MAIN_CONTENT_WAIT_TIMEOUT_MS = 15000
BODY_WAIT_TIMEOUT_MS = 15000
SECTION_SETTLE_MS = 600

# Email date display setting.
DISPLAY_TIMEZONE = "America/Los_Angeles"

# Groq summarization settings.
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
MIN_SUMMARY_BULLETS = 3
MAX_SUMMARY_BULLETS = 7

# Gmail SMTP settings. The addresses and login details come from .env.
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_TIMEOUT_SECONDS = 30.0

# Requests are sent one at a time. Wait a full minute after each Groq request
# so its tokens age out of the per-minute limit before the next request starts.
GROQ_REQUEST_TIMEOUT_SECONDS = 60.0
SUMMARY_DELAY_SECONDS = 60.0
