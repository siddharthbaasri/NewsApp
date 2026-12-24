"""Selects and summarizes articles with Groq, with simple fallbacks."""

import os
import time

from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, ConfigDict, Field

from newsapp.config import (
    DEFAULT_GROQ_MODEL,
    GROQ_REQUEST_TIMEOUT_SECONDS,
    MAX_ARTICLES_TOTAL,
    MAX_SUMMARY_BULLETS,
    MIN_SUMMARY_BULLETS,
    SUMMARY_DELAY_SECONDS,
)
from newsapp.models import Article, Section, Summary
from newsapp.Model.prompt import SELECTION_SYSTEM_PROMPT, SUMMARY_SYSTEM_PROMPT

FALLBACK_MESSAGE = "Something went wrong while summarizing this article."


class ArticleSelectionResponse(BaseModel):
    """The selection shape Groq must follow, enforced by strict structured outputs."""

    model_config = ConfigDict(extra="forbid")

    selected_numbers: list[int] = Field(
        min_length=1,
        max_length=MAX_ARTICLES_TOTAL,
        description="Candidate numbers chosen for the digest.",
    )


class ArticleSummaryResponse(BaseModel):
    """The summary shape Groq must follow, enforced by strict structured outputs."""

    model_config = ConfigDict(extra="forbid")

    bullets: list[str] = Field(
        min_length=MIN_SUMMARY_BULLETS,
        max_length=MAX_SUMMARY_BULLETS,
        description="3 to 7 concise bullet points with the key facts.",
    )
    why_it_matters: str = Field(
        min_length=1,
        description="2 or 3 sentences explaining why the story matters.",
    )


SELECTION_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "article_selection",
        "strict": True,
        "schema": ArticleSelectionResponse.model_json_schema(),
    },
}

# Groq's structured output setting makes the model return JSON that matches
# ArticleSummaryResponse exactly, so we do not need to parse tokens by hand.
SUMMARY_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "article_summary",
        "strict": True,
        "schema": ArticleSummaryResponse.model_json_schema(),
    },
}


def _flatten_articles(
    recent_by_section: dict[Section, list[Article]],
) -> list[Article]:
    """Return all recent articles in section order."""
    return [
        article
        for articles in recent_by_section.values()
        for article in articles
    ]


def _format_candidate(number: int, article: Article) -> str:
    """Format one article's metadata for the selection prompt."""
    title = " ".join(article.title.split())
    description = " ".join((article.description or article.body_text).split())[:240]
    return (
        f"{number}. [{article.section.label}] {title}\n"
        f"   Description: {description or 'No description'}"
    )


def build_selection_messages(
    recent_by_section: dict[Section, list[Article]],
) -> list[dict[str, str]]:
    """Build prompts asking Groq to choose candidates for the digest."""
    candidates = _flatten_articles(recent_by_section)
    lines = [
        _format_candidate(number, article)
        for number, article in enumerate(candidates, start=1)
    ]
    return [
        {"role": "system", "content": SELECTION_SYSTEM_PROMPT},
        {"role": "user", "content": "Candidates:\n" + "\n".join(lines)},
    ]


def build_summary_messages(article: Article) -> list[dict[str, str]]:
    """Build the system and user prompts that ask Groq to summarize one article."""
    user_prompt = (
        f"Title: {article.title}\n\n"
        f"Description: {article.description}\n\n"
        f"Article text:\n{article.body_text}"
    )
    return [
        {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]


def build_fallback_summary(article: Article) -> Summary:
    """Return a simple fallback summary with the article title and an error message."""
    return Summary(
        bullets=[article.title],
        why_it_matters=FALLBACK_MESSAGE,
        is_fallback=True,
    )


class GroqSummarizer:
    """Selects and summarizes articles with Groq, one request at a time."""

    def __init__(self) -> None:
        """Load .env, read the model and API key, and create the Groq client."""
        load_dotenv()
        self.model = os.environ.get("GROQ_MODEL", DEFAULT_GROQ_MODEL)
        self.api_key = os.environ["GROQ_API_KEY"]
        self.client = Groq(
            api_key=self.api_key,
            timeout=GROQ_REQUEST_TIMEOUT_SECONDS,
            max_retries=0,
        )

    def select_articles(
        self, recent_by_section: dict[Section, list[Article]]
    ) -> list[Article]:
        """Ask Groq to choose the digest's articles from the recent candidates."""
        candidates = _flatten_articles(recent_by_section)
        if not candidates:
            return []
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=build_selection_messages(recent_by_section),
                response_format=SELECTION_RESPONSE_FORMAT,
            )
            result = ArticleSelectionResponse.model_validate_json(
                response.choices[0].message.content
            )
        except Exception:
            # Groq is external, so a failed selection should not crash the run.
            return []

        selected_articles = []
        seen_numbers = set()
        for number in result.selected_numbers:
            if 1 <= number <= len(candidates) and number not in seen_numbers:
                seen_numbers.add(number)
                selected_articles.append(candidates[number - 1])
        return selected_articles

    def summarize_articles(self, articles: list[Article]) -> list[Summary]:
        """Summarize each article in order, pausing between requests for rate limits."""
        summaries = []
        for position, article in enumerate(articles, start=1):
            summaries.append(self.summarize_article(article))
            # Don't wait unnecessarily after the last article.
            if position < len(articles):
                time.sleep(SUMMARY_DELAY_SECONDS)
        return summaries

    def summarize_article(self, article: Article) -> Summary:
        """Ask Groq for one summary, using a fallback if the request or reply fails."""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=build_summary_messages(article),
                response_format=SUMMARY_RESPONSE_FORMAT,
            )
            result = ArticleSummaryResponse.model_validate_json(
                response.choices[0].message.content
            )
        except Exception:
            # Groq is external, so a failed request should not stop the digest.
            return build_fallback_summary(article)

        return Summary(
            bullets=result.bullets,
            why_it_matters=result.why_it_matters,
        )
