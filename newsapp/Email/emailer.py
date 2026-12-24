"""Builds the HTML digest email and sends it through Gmail's SMTP server."""

from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import formatdate
import html
import os
import smtplib
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from newsapp.config import (
    DISPLAY_TIMEZONE,
    SMTP_HOST,
    SMTP_PORT,
    SMTP_TIMEOUT_SECONDS,
)
from newsapp.models import Article, Summary


def build_email_subject(now: datetime | None = None) -> str:
    """Return the digest subject with today's date in Pacific time."""
    local_time = (now or datetime.now(timezone.utc)).astimezone(
        ZoneInfo(DISPLAY_TIMEZONE)
    )
    return f"NewsApp daily digest - {local_time:%b %d, %Y}"


def format_published_date(published_at: datetime | None) -> str:
    """Format an optional publication date in Pacific time for the email."""
    if published_at is None:
        return "Unknown date"
    local_time = published_at.astimezone(ZoneInfo(DISPLAY_TIMEZONE))
    hour = local_time.hour % 12 or 12
    period = "AM" if local_time.hour < 12 else "PM"
    return (
        f"{local_time:%b %d, %Y} at {hour}:{local_time.minute:02d} "
        f"{period} {local_time.tzname()}"
    )


def _build_html_article(article: Article, summary: Summary) -> str:
    """Build the HTML for one article and its summary."""
    title = html.escape(article.title)
    url = html.escape(article.url, quote=True)
    source = html.escape(article.section.label)
    published = html.escape(format_published_date(article.published_at))
    bullets = "".join(f"<li>{html.escape(bullet)}</li>" for bullet in summary.bullets)
    why_it_matters = html.escape(summary.why_it_matters)
    return (
        '<article style="margin-bottom: 28px; padding-bottom: 16px; '
        'border-bottom: 1px solid #ddd;">'
        f'<h2 style="margin-bottom: 4px;"><a href="{url}">{title}</a></h2>'
        f'<p style="color: #555; margin-top: 0;"><strong>Source:</strong> {source} '
        f"&middot; <strong>Published:</strong> {published}</p>"
        f"<ul>{bullets}</ul>"
        f"<p><strong>Why it matters:</strong> {why_it_matters}</p>"
        "</article>"
    )


def build_html_body(articles: list[Article], summaries: list[Summary]) -> str:
    """Build the HTML body of the digest email."""
    parts = [
        '<!DOCTYPE html><html><body style="font-family: Arial, sans-serif; '
        'line-height: 1.5; color: #222; max-width: 680px; margin: auto;">',
        f"<h1>NewsApp daily digest</h1><p>{len(articles)} selected articles</p>",
    ]
    for article, summary in zip(articles, summaries, strict=True):
        parts.append(_build_html_article(article, summary))
    parts.append("</body></html>")
    return "\n".join(parts)


def build_digest_message(
    articles: list[Article],
    summaries: list[Summary],
    *,
    sender: str,
    recipient: str,
    subject: str,
) -> EmailMessage:
    """Build one HTML email for the digest."""
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    message["Date"] = formatdate(localtime=True)
    message.set_content(build_html_body(articles, summaries), subtype="html")
    return message


def send_email(message: EmailMessage, username: str, password: str) -> None:
    """Send one email through Gmail SMTP using STARTTLS."""
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=SMTP_TIMEOUT_SECONDS) as server:
        server.starttls()
        server.login(username, password)
        server.send_message(message)


def send_digest_email(articles: list[Article], summaries: list[Summary]) -> None:
    """Build and send the digest email; do nothing when empty or delivery fails."""
    if not articles:
        return

    load_dotenv()
    message = build_digest_message(
        articles,
        summaries,
        sender=os.environ["EMAIL_FROM"],
        recipient=os.environ["EMAIL_TO"],
        subject=build_email_subject(),
    )
    username = os.environ["SMTP_USERNAME"]
    password = os.environ["SMTP_PASSWORD"]

    try:
        send_email(message, username, password)
    except (smtplib.SMTPException, OSError):
        # Delivery problems should not stop the rest of the run.
        return
