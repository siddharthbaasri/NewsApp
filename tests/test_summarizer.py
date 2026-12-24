"""Offline tests for Groq summarization, structured outputs, delays, and fallbacks."""

from types import SimpleNamespace

import pytest

from newsapp.Model import summarizer
from newsapp.config import (
    DEFAULT_GROQ_MODEL,
    MAX_SUMMARY_BULLETS,
    MIN_SUMMARY_BULLETS,
    SUMMARY_DELAY_SECONDS,
)
from newsapp.models import Article, Section, Summary
from newsapp.Model.prompt import SELECTION_SYSTEM_PROMPT, SUMMARY_SYSTEM_PROMPT
from newsapp.Model.summarizer import (
    FALLBACK_MESSAGE,
    GroqSummarizer,
    build_fallback_summary,
    build_selection_messages,
    build_summary_messages,
)

SECTION = Section(
    source="TechCrunch",
    category="Artificial Intelligence",
    site="techcrunch",
    url="https://techcrunch.com/category/artificial-intelligence/",
)


def make_article(**overrides) -> Article:
    """Create a simple Article for tests, replacing any fields given."""
    values = {
        "title": "Startup launches new AI tool",
        "url": "https://example.com/story",
        "section": SECTION,
        "author": "Jane Doe",
        "description": "A short description of the story.",
        "body_text": "First sentence of the article. Second sentence.",
    }
    values.update(overrides)
    return Article(**values)


class FakeGroqClient:
    """Stand-in for the Groq SDK client that returns preset replies or errors."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        """Record the request and return the next preset reply or raise it."""
        self.calls.append(kwargs)
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        message = SimpleNamespace(content=result)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def make_summarizer(monkeypatch, responses, model_env=None):
    """Build a GroqSummarizer with a fake Groq client and isolated environment."""
    fake_client = FakeGroqClient(responses)
    constructor_calls = []

    def fake_groq(**kwargs):
        constructor_calls.append(kwargs)
        return fake_client

    monkeypatch.setattr(summarizer, "load_dotenv", lambda: None)
    monkeypatch.setattr(summarizer, "Groq", fake_groq)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    if model_env is None:
        monkeypatch.delenv("GROQ_MODEL", raising=False)
    else:
        monkeypatch.setenv("GROQ_MODEL", model_env)

    instance = GroqSummarizer()
    return instance, fake_client, constructor_calls


def test_selection_messages_include_prompt_and_candidate_details():
    first = make_article(title="First story")
    second = make_article(
        title="Second story",
        description="",
        body_text="Body snippet for the second story. More text.",
    )

    messages = build_selection_messages({SECTION: [first, second]})

    assert messages[0] == {"role": "system", "content": SELECTION_SYSTEM_PROMPT}
    assert messages[1]["role"] == "user"
    assert "1. [TechCrunch - Artificial Intelligence] First story" in messages[1]["content"]
    assert "Description: A short description of the story." in messages[1]["content"]
    assert "2. [TechCrunch - Artificial Intelligence] Second story" in messages[1]["content"]
    assert "Description: Body snippet for the second story. More text." in messages[1]["content"]


def test_select_articles_asks_groq_and_returns_chosen_articles(monkeypatch):
    articles = [
        make_article(title="First story", url="https://example.com/1"),
        make_article(title="Second story", url="https://example.com/2"),
        make_article(title="Third story", url="https://example.com/3"),
    ]
    instance, fake_client, _ = make_summarizer(
        monkeypatch, ['{"selected_numbers": [3, 1]}']
    )

    selected = instance.select_articles({SECTION: articles})

    assert selected == [articles[2], articles[0]]
    call = fake_client.calls[0]
    assert call["model"] == DEFAULT_GROQ_MODEL
    assert call["messages"][0] == {
        "role": "system",
        "content": SELECTION_SYSTEM_PROMPT,
    }
    response_format = call["response_format"]
    assert response_format["type"] == "json_schema"
    json_schema = response_format["json_schema"]
    assert json_schema["name"] == "article_selection"
    assert json_schema["strict"] is True
    schema = json_schema["schema"]
    assert schema["additionalProperties"] is False
    assert schema["required"] == ["selected_numbers"]
    numbers_schema = schema["properties"]["selected_numbers"]
    assert numbers_schema["minItems"] == 1
    assert numbers_schema["maxItems"] == 12


def test_select_articles_ignores_duplicate_and_out_of_range_numbers(monkeypatch):
    articles = [
        make_article(title="First story", url="https://example.com/1"),
        make_article(title="Second story", url="https://example.com/2"),
    ]
    instance, _, _ = make_summarizer(
        monkeypatch, ['{"selected_numbers": [2, 2, 99, 1]}']
    )

    assert instance.select_articles({SECTION: articles}) == [articles[1], articles[0]]


def test_select_articles_returns_empty_when_no_candidates(monkeypatch):
    instance, fake_client, _ = make_summarizer(monkeypatch, [])

    assert instance.select_articles({SECTION: []}) == []
    assert fake_client.calls == []


def test_select_articles_returns_empty_when_selection_fails(monkeypatch):
    instance, _, _ = make_summarizer(monkeypatch, [RuntimeError("network down")])

    assert instance.select_articles({SECTION: [make_article()]}) == []


def test_select_articles_returns_empty_when_reply_does_not_match_schema(monkeypatch):
    instance, _, _ = make_summarizer(monkeypatch, ['{"selected_numbers": []}'])

    assert instance.select_articles({SECTION: [make_article()]}) == []


def test_summary_messages_include_system_prompt_and_full_article():
    long_body = "A" * 14_000 + "MIDDLE-PART" + "B" * 7_000
    article = make_article(title="My headline", body_text=long_body)

    messages = build_summary_messages(article)

    assert messages[0] == {"role": "system", "content": SUMMARY_SYSTEM_PROMPT}
    assert messages[1]["role"] == "user"
    assert "Title: My headline" in messages[1]["content"]
    assert "Description: A short description of the story." in messages[1]["content"]
    assert long_body in messages[1]["content"]


def test_constructor_reads_environment_and_creates_client(monkeypatch):
    _, _, constructor_calls = make_summarizer(monkeypatch, [])

    assert constructor_calls == [
        {"api_key": "test-key", "timeout": 60.0, "max_retries": 0}
    ]


def test_constructor_uses_default_model_and_environment_override(monkeypatch):
    default_instance, _, _ = make_summarizer(monkeypatch, [])
    assert default_instance.model == DEFAULT_GROQ_MODEL

    custom_instance, _, _ = make_summarizer(
        monkeypatch, [], model_env="openai/gpt-oss-20b"
    )
    assert custom_instance.model == "openai/gpt-oss-20b"


def test_summarize_article_returns_valid_groq_summary(monkeypatch):
    content = (
        '{"bullets": ["One.", "Two.", "Three."], '
        '"why_it_matters": "Because it matters."}'
    )
    instance, fake_client, _ = make_summarizer(monkeypatch, [content])

    summary = instance.summarize_article(make_article())

    assert summary == Summary(
        bullets=["One.", "Two.", "Three."],
        why_it_matters="Because it matters.",
    )
    assert fake_client.calls[0]["model"] == DEFAULT_GROQ_MODEL
    assert fake_client.calls[0]["messages"][0]["role"] == "system"


def test_summarize_article_uses_simple_fallback_when_api_call_fails(monkeypatch):
    instance, _, _ = make_summarizer(monkeypatch, [RuntimeError("network down")])

    summary = instance.summarize_article(make_article())

    assert summary.bullets == ["Startup launches new AI tool"]
    assert summary.why_it_matters == FALLBACK_MESSAGE
    assert summary.is_fallback is True


def test_summarize_article_asks_groq_for_strict_structured_output(monkeypatch):
    content = (
        '{"bullets": ["One.", "Two.", "Three."], '
        '"why_it_matters": "Because it matters."}'
    )
    instance, fake_client, _ = make_summarizer(monkeypatch, [content])

    instance.summarize_article(make_article())

    call = fake_client.calls[0]
    response_format = call["response_format"]
    assert response_format["type"] == "json_schema"
    json_schema = response_format["json_schema"]
    assert json_schema["name"] == "article_summary"
    assert json_schema["strict"] is True

    schema = json_schema["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"bullets", "why_it_matters"}
    bullets_schema = schema["properties"]["bullets"]
    assert bullets_schema["minItems"] == MIN_SUMMARY_BULLETS == 3
    assert bullets_schema["maxItems"] == MAX_SUMMARY_BULLETS == 7


@pytest.mark.parametrize(
    "content",
    [
        "",
        "not json at all",
        '{"bullets": ["One.", "Two."], "why_it_matters": "It matters."}',
        (
            '{"bullets": ["1.", "2.", "3.", "4.", "5.", "6.", "7.", "8."], '
            '"why_it_matters": "Why."}'
        ),
        '{"bullets": ["One.", "Two.", "Three."], "why_it_matters": ""}',
        (
            '{"bullets": ["One.", "Two.", "Three."], '
            '"why_it_matters": "Why.", "extra": "x"}'
        ),
        '{"bullets": ["One.", "Two.", "Three."]}',
        '{"why_it_matters": "Why."}',
    ],
)
def test_summarize_article_uses_fallback_when_reply_does_not_match_schema(
    monkeypatch, content
):
    instance, _, _ = make_summarizer(monkeypatch, [content])

    summary = instance.summarize_article(make_article())

    assert summary.is_fallback is True
    assert summary.bullets == ["Startup launches new AI tool"]
    assert summary.why_it_matters == FALLBACK_MESSAGE


def test_summarize_articles_pauses_between_articles(monkeypatch, capsys):
    first_reply = (
        '{"bullets": ["One.", "Two.", "Three."], "why_it_matters": "Why one."}'
    )
    second_reply = (
        '{"bullets": ["Four.", "Five.", "Six."], "why_it_matters": "Why two."}'
    )
    instance, fake_client, _ = make_summarizer(
        monkeypatch, [first_reply, second_reply]
    )
    waits = []
    monkeypatch.setattr(summarizer.time, "sleep", waits.append)
    articles = [
        make_article(title="First story", url="https://example.com/1"),
        make_article(title="Second story", url="https://example.com/2"),
    ]

    summaries = instance.summarize_articles(articles)

    assert [summary.bullets for summary in summaries] == [
        ["One.", "Two.", "Three."],
        ["Four.", "Five.", "Six."],
    ]
    assert waits == [SUMMARY_DELAY_SECONDS]
    assert len(fake_client.calls) == 2
    assert capsys.readouterr().out == ""


def test_summarize_articles_does_not_wait_after_the_last_article(monkeypatch):
    reply = '{"bullets": ["One.", "Two.", "Three."], "why_it_matters": "Why."}'
    instance, _, _ = make_summarizer(monkeypatch, [reply])
    waits = []
    monkeypatch.setattr(summarizer.time, "sleep", waits.append)

    instance.summarize_articles([make_article()])

    assert waits == []


def test_rate_limit_error_falls_back_without_retrying(monkeypatch):
    reply = '{"bullets": ["One.", "Two.", "Three."], "why_it_matters": "Why."}'
    instance, fake_client, _ = make_summarizer(
        monkeypatch, [RuntimeError("429 rate limited"), reply]
    )
    waits = []
    monkeypatch.setattr(summarizer.time, "sleep", waits.append)

    summaries = instance.summarize_articles([make_article()])

    assert summaries[0].is_fallback is True
    assert len(fake_client.calls) == 1
    assert waits == []


def test_summarize_articles_returns_empty_list_for_no_articles(monkeypatch):
    instance, _, _ = make_summarizer(monkeypatch, [])

    assert instance.summarize_articles([]) == []


def test_fallback_summary_has_only_title_and_error_message():
    article = make_article(title="Example headline")

    summary = build_fallback_summary(article)

    assert summary == Summary(
        bullets=["Example headline"],
        why_it_matters=FALLBACK_MESSAGE,
        is_fallback=True,
    )
