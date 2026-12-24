"""Loads the recorded sample digest for fast offline tests and email previews."""

from datetime import datetime
import json
from pathlib import Path

from newsapp.config import SECTIONS
from newsapp.models import Article, Summary

SAMPLE_SUMMARIES_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "last_summaries.json"
)


def load_sample_digest(
    path: str | Path = SAMPLE_SUMMARIES_PATH,
) -> tuple[list[Article], list[Summary]]:
    """Load recorded articles and summaries from the sample JSON file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    sections_by_label = {section.label: section for section in SECTIONS}
    articles = []
    summaries = []
    for record in data["summaries"]:
        published_at = record.get("published_at")
        articles.append(
            Article(
                title=record["title"],
                url=record["url"],
                section=sections_by_label[record["source"]],
                published_at=(
                    datetime.fromisoformat(published_at) if published_at else None
                ),
            )
        )
        summaries.append(
            Summary(
                bullets=record["bullets"],
                why_it_matters=record["why_it_matters"],
                is_fallback=record.get("is_fallback", False),
            )
        )
    return articles, summaries
