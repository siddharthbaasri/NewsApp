"""Offline tests for building and sending the digest email."""

from datetime import datetime, timezone
import smtplib

import pytest

from newsapp.Email import emailer
from newsapp.config import SMTP_HOST, SMTP_PORT, SMTP_TIMEOUT_SECONDS
from newsapp.Email.emailer import (
    build_digest_message,
    build_email_subject,
    build_html_body,
    send_digest_email,
)
from newsapp.models import Article, Section, Summary


TECH_SECTION = Section(
    source="TechCrunch",
    category="Artificial Intelligence",
    site="techcrunch",
    url="https://techcrunch.com/category/artificial-intelligence/",
)
DATA_SECTION = Section(
    source="VentureBeat",
    category="Data",
    site="venturebeat",
    url="https://venturebeat.com/category/data",
)


def make_article(**overrides) -> Article:
    """Create a simple Article for tests, replacing any fields given."""
    values = {
        "title": "Startup launches new AI tool",
        "url": "https://example.com/ai-tool",
        "section": TECH_SECTION,
        "author": "Jane Doe",
        "published_at": datetime(2026, 12, 22, 17, 0, tzinfo=timezone.utc),
        "description": "A short description of the story.",
        "body_text": "Opening sentence of the article. More text here.",
    }
    values.update(overrides)
    return Article(**values)


def make_summary(**overrides) -> Summary:
    """Create a simple Summary for tests, replacing any fields given."""
    values = {
        "bullets": ["First key fact.", "Second key fact."],
        "why_it_matters": "This story matters to readers.",
    }
    values.update(overrides)
    return Summary(**values)


def make_fake_smtp(error: Exception | None = None):
    """Return a fake SMTP class and a list that collects its instances."""
    created = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            self.host = host
            self.port = port
            self.timeout = timeout
            self.started_tls = False
            self.login_args = None
            self.sent_messages = []
            created.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        def starttls(self):
            if error is not None:
                raise error
            self.started_tls = True

        def login(self, username, password):
            self.login_args = (username, password)

        def send_message(self, message):
            self.sent_messages.append(message)

    return FakeSMTP, created


def set_email_env(monkeypatch) -> None:
    """Give the emailer fake environment values instead of loading .env."""
    monkeypatch.setattr(emailer, "load_dotenv", lambda: None)
    monkeypatch.setenv("SMTP_USERNAME", "sender@example.com")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password")
    monkeypatch.setenv("EMAIL_FROM", "sender@example.com")
    monkeypatch.setenv("EMAIL_TO", "recipient@example.com")


def test_html_body_lists_every_article_with_summary():
    first = make_article()
    second = make_article(
        title="Second story",
        url="https://example.com/second",
        section=DATA_SECTION,
        author="John Smith",
        published_at=None,
        body_text="Second article body that should not be emailed.",
    )
    summaries = [
        make_summary(),
        make_summary(
            bullets=["Second bullet."],
            why_it_matters="Second story matters too.",
        ),
    ]

    body = build_html_body([first, second], summaries)

    assert "NewsApp daily digest" in body
    assert "2 selected articles" in body
    assert (
        '<a href="https://example.com/ai-tool">Startup launches new AI tool</a>'
        in body
    )
    assert "TechCrunch - Artificial Intelligence" in body
    assert "Dec 22, 2026 at 9:00 AM PST" in body
    assert "<li>First key fact.</li>" in body
    assert "<li>Second key fact.</li>" in body
    assert "<strong>Why it matters:</strong> This story matters to readers." in body
    assert '<a href="https://example.com/second">Second story</a>' in body
    assert "VentureBeat - Data" in body
    assert "Unknown date" in body
    assert "<li>Second bullet.</li>" in body
    assert "<strong>Why it matters:</strong> Second story matters too." in body
    assert body.index("Startup launches new AI tool") < body.index("Second story")


def test_html_body_does_not_include_author_description_or_body_text():
    body = build_html_body([make_article()], [make_summary()])

    assert "Jane Doe" not in body
    assert "A short description of the story." not in body
    assert "Opening sentence of the article." not in body


def test_html_body_links_titles_and_escapes_text():
    article = make_article(
        title='Startup <script>alert("x")</script>',
        url="https://example.com/story?a=1&b=2",
    )
    summary = make_summary(
        bullets=["Cats & dogs <b>love</b> news."],
        why_it_matters='Why <it> matters & "more".',
    )

    body = build_html_body([article], [summary])

    assert (
        '<a href="https://example.com/story?a=1&amp;b=2">'
        "Startup &lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;</a>"
    ) in body
    assert "<script>" not in body
    assert "Cats &amp; dogs &lt;b&gt;love&lt;/b&gt; news." in body
    assert "Why &lt;it&gt; matters &amp; &quot;more&quot;." in body
    assert "TechCrunch - Artificial Intelligence" in body
    assert "Dec 22, 2026" in body
    assert "Jane Doe" not in body
    assert "Opening sentence of the article." not in body


def test_subject_uses_the_pacific_calendar_date():
    late_utc = datetime(2026, 12, 23, 2, 0, tzinfo=timezone.utc)
    daytime_utc = datetime(2026, 12, 23, 20, 0, tzinfo=timezone.utc)

    assert build_email_subject(late_utc) == "NewsApp daily digest - Dec 22, 2026"
    assert build_email_subject(daytime_utc) == "NewsApp daily digest - Dec 23, 2026"


def test_build_digest_message_is_html_only():
    article = make_article()
    summary = make_summary()

    message = build_digest_message(
        [article],
        [summary],
        sender="Sender <sender@example.com>",
        recipient="recipient@example.com",
        subject="NewsApp daily digest - Dec 22, 2026",
    )

    assert message["Subject"] == "NewsApp daily digest - Dec 22, 2026"
    assert message["From"] == "Sender <sender@example.com>"
    assert message["To"] == "recipient@example.com"
    assert message["Date"]

    assert message.get_content_type() == "text/html"
    assert not message.is_multipart()
    assert message.get_body(preferencelist=("plain",)) is None

    html_part = message.get_body(preferencelist=("html",))
    assert html_part is not None
    assert html_part.get_content().rstrip("\n") == build_html_body(
        [article], [summary]
    ).rstrip("\n")


def test_send_digest_email_uses_starttls_login_and_sends(monkeypatch, capsys):
    set_email_env(monkeypatch)
    fake_smtp, created = make_fake_smtp()
    monkeypatch.setattr(emailer.smtplib, "SMTP", fake_smtp)
    article = make_article()
    summary = make_summary()

    send_digest_email([article], [summary])

    assert len(created) == 1
    smtp = created[0]
    assert smtp.host == SMTP_HOST == "smtp.gmail.com"
    assert smtp.port == SMTP_PORT == 587
    assert smtp.timeout == SMTP_TIMEOUT_SECONDS
    assert smtp.started_tls is True
    assert smtp.login_args == ("sender@example.com", "app-password")
    assert len(smtp.sent_messages) == 1

    message = smtp.sent_messages[0]
    assert message["Subject"].startswith("NewsApp daily digest - ")
    assert message["From"] == "sender@example.com"
    assert message["To"] == "recipient@example.com"
    assert message.get_content_type() == "text/html"
    assert message.get_body(preferencelist=("plain",)) is None
    html_body = message.get_body(preferencelist=("html",)).get_content()
    assert "Startup launches new AI tool" in html_body
    assert "https://example.com/ai-tool" in html_body
    assert "First key fact." in html_body
    assert "This story matters to readers." in html_body

    assert capsys.readouterr().out == ""


def test_send_digest_email_skips_when_no_articles_are_selected(monkeypatch, capsys):
    def fail_load_dotenv():
        raise AssertionError("load_dotenv should not run without articles")

    monkeypatch.setattr(emailer, "load_dotenv", fail_load_dotenv)
    fake_smtp, created = make_fake_smtp()
    monkeypatch.setattr(emailer.smtplib, "SMTP", fake_smtp)

    send_digest_email([], [])

    assert created == []
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    "error",
    [
        OSError("network unreachable"),
        smtplib.SMTPAuthenticationError(535, b"Bad credentials"),
    ],
)
def test_send_digest_email_ignores_sending_failures(
    monkeypatch, capsys, error
):
    set_email_env(monkeypatch)
    fake_smtp, created = make_fake_smtp(error=error)
    monkeypatch.setattr(emailer.smtplib, "SMTP", fake_smtp)

    send_digest_email([make_article()], [make_summary()])

    assert len(created) == 1
    assert created[0].sent_messages == []
    assert capsys.readouterr().out == ""


def test_send_digest_email_raises_when_a_setting_is_missing(monkeypatch):
    set_email_env(monkeypatch)
    monkeypatch.delenv("EMAIL_FROM")
    fake_smtp, created = make_fake_smtp()
    monkeypatch.setattr(emailer.smtplib, "SMTP", fake_smtp)

    with pytest.raises(KeyError, match="EMAIL_FROM"):
        send_digest_email([make_article()], [make_summary()])

    assert created == []
