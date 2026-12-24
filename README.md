# NewsApp

A small Python program that fetches recent technology news from TechCrunch and
VentureBeat, selects and summarizes the articles with Groq, and emails a daily
digest.

The project is built in five parts:

1. **Fetch and select articles** (done)
2. **Select and summarize articles with Groq** (done)
3. **Send the digest email** (done)
4. Skip articles that were already sent
5. Run every day with GitHub Actions

## Part 1: Fetch and select articles

The program opens the TechCrunch and VentureBeat section pages in a hidden
headless Chrome browser using [agent-browser](https://agent-browser.dev/), follows
the newest article links, and extracts each article's title, author,
publication date, link, and body text. It then selects the articles for the
daily digest.

### First-time setup

1. Install [uv](https://docs.astral.sh/uv/) if it is not already installed.
2. Install the Python dependencies from this folder:

   ```sh
   uv sync
   ```

3. Install [agent-browser](https://agent-browser.dev/) and its headless Chrome
   browser. On macOS with Homebrew:

   ```sh
   brew install agent-browser
   agent-browser install
   ```

   On other systems, install Node.js 22 or newer, then run:

   ```sh
   npm install -g agent-browser
   agent-browser install
   ```

### Run

```sh
uv run main.py
```

No browser window opens. The run fetches about 80 candidate pages and usually
takes under a minute. It keeps articles from the last 48 hours, then Groq
selects up to 12 for the digest email.

Selection settings such as the 48-hour window and article limits live in
`newsapp/config.py`.

### Run the tests

```sh
uv run pytest
```

## Part 2: Select and summarize articles with Groq

After keeping recent articles (last 48 hours), the program asks
[Groq](https://groq.com/) to choose up to 12 for the digest. It sends compact
candidate metadata — title, section, and description — and Groq returns the
candidate numbers to include. The program then sends each chosen article to
Groq one at a time and builds a summary with:

- 3–7 concise bullet points
- 2–3 sentences explaining why the story matters

Both selection and summaries use a strict JSON schema generated from a
Pydantic model, so replies are validated directly into Python objects instead
of being parsed by hand. If a selection request fails or returns no valid
candidate numbers, that run skips emailing. If a summary request fails or its
reply does not match the schema, that article gets a clearly labeled fallback
summary with just the article title and a short message that something went
wrong, and the run continues.

### Groq setup

1. Create a free API key at <https://console.groq.com/keys>.
2. Copy `.env.example` to `.env` in this folder:

   ```sh
   cp .env.example .env
   ```

3. Open `.env` and fill in your key locally:

   ```dotenv
   GROQ_API_KEY=your_key_here
   GROQ_MODEL=openai/gpt-oss-120b
   ```

   `.env` is ignored by Git. Do not share or commit your real key.
   `GROQ_MODEL` is optional; it defaults to `openai/gpt-oss-120b`. The model
   must support Groq strict structured outputs with JSON schema.

The program reads both values from `.env`, so make sure that file exists with
your key before running.

### Run

```sh
uv run main.py
```

Groq requests are sent one at a time. The program waits 60 seconds after
selecting articles before requesting the first summary, and 60 seconds after
each summary before the next request. This keeps both requests and tokens
under Groq's free-tier limits for `openai/gpt-oss-120b` (about 10 requests per
minute, 100 requests per day, 8,000 tokens per minute, and 200,000 tokens per
day at the time of writing). A long article can use 5,000 or more tokens, so a
shorter pause can let two requests land in the same minute and hit the
tokens-per-minute limit. A full 12-article run therefore takes about 13 minutes
including page fetching. Check your current limits on the Groq console limits
page.

There is no retry logic: if a selection request fails, the run skips emailing;
if a summary request fails (for example, an HTTP 429 rate-limit error or a
network problem) or its reply does not match the schema, that article gets the
simple fallback summary and the program moves on to the next article. A single
article whose prompt and reply exceed 8,000 tokens can still hit the limit and
use the fallback. The pause between requests and request timeout live in
`newsapp/config.py`.

The full article body (along with the title and description) is sent to Groq
for summarization. Selection sends only the shorter metadata shown in the
prompt. The prompts live in `newsapp/Model/prompt.py`.

### Run the tests

```sh
uv run pytest
```

The model tests use a fake Groq client, so they stay offline and fast.

### Sample summaries for offline testing

`data/last_summaries.json` is a captured sample of real Groq output from one
live run. It contains `saved_at`, `model`, and one summary per article with
`title`, `url`, `source`, `published_at`, `bullets`, `why_it_matters`, and
`is_fallback`.

Use this file as a fixture for offline tests instead of calling Groq or
rerunning the full pipeline. It is a static sample and is not modified by the
program. `newsapp/sample_digest.py` loads it into `Article` and `Summary`
objects.

### Replay the sample digest

```sh
uv run python scripts/send_sample_digest.py
```

That prints the email subject and HTML body without sending anything.
To send the sample email through your real Gmail SMTP settings, add `--send`:

```sh
uv run python scripts/send_sample_digest.py --send
```

The replay script skips the browser and Groq, so it runs in seconds.

## Part 3: Send the digest email

After summaries are created, the program builds an HTML email and sends it
through Gmail's SMTP server using Python's built-in `smtplib` (no extra
dependency). The subject includes today's date in Pacific time, for example
`NewsApp daily digest - Dec 23, 2026`.

Each selected article in the email includes:

- its title, linked to the article
- the source and section (for example `TechCrunch - Artificial Intelligence`)
- the publication date
- the summary bullet points
- the why-it-matters explanation

The author, description, and article body are not included in the email. HTML
text from articles and summaries is escaped before it goes into the email.

### Email setup

The email is sent through Gmail SMTP (`smtp.gmail.com`, port 587 with
STARTTLS). Gmail requires an app password, not your normal account password:

1. Turn on 2-Step Verification for your Google Account.
2. Create an app password at <https://myaccount.google.com/apppasswords>.
3. Add these lines to the `.env` file in this folder:

   ```dotenv
   SMTP_USERNAME=your_gmail_address@gmail.com
   SMTP_PASSWORD=your_16_character_app_password
   EMAIL_FROM=your_gmail_address@gmail.com
   EMAIL_TO=siddharthbaasri@gmail.com
   ```

   `SMTP_USERNAME` and `EMAIL_FROM` are the same Gmail address. `EMAIL_TO` is the
   only recipient and is set to `siddharthbaasri@gmail.com` in `.env.example`.
   Do not share or commit your app password.

The SMTP host, port, and timeout live in `newsapp/config.py`.

### Run

```sh
uv run main.py
```

The program runs silently:

- If articles were selected, it builds and sends the digest email.
- If no articles were selected, it skips sending.
- If the SMTP connection, login, or send fails, it ignores the error and
  finishes normally (exit code 0). There is no retry.
- If a required email setting is missing, the program stops with an error
  naming the setting.

### Run the tests

```sh
uv run pytest
```

The email tests use a fake SMTP server, so they stay offline and never send
real email.

## Project layout

| File | Purpose |
| --- | --- |
| `main.py` | Command-line entry point |
| `.env.example` | Example local settings file (copy to `.env`) |
| `newsapp/config.py` | Section URLs, site rules, limits, timeouts, Groq and SMTP settings |
| `newsapp/models.py` | `Section`, `SiteRules`, `Article`, `ArticleLink`, and `Summary` data objects |
| `newsapp/AgentBrowser/browser.py` | Runs agent-browser commands and closes the browser session |
| `newsapp/AgentBrowser/discovery.py` | Finds article links on section pages |
| `newsapp/AgentBrowser/extractor.py` | Extracts article details and body text |
| `newsapp/Model/prompt.py` | System prompts sent to Groq for selecting and summarizing |
| `newsapp/Model/summarizer.py` | `GroqSummarizer` class for selecting and summarizing, delays, and fallbacks |
| `newsapp/Email/emailer.py` | Builds the HTML digest email and sends it through Gmail SMTP |
| `newsapp/Pipeline/selection.py` | Filters recent articles by publication time |
| `newsapp/Pipeline/pipeline.py` | Runs the fetch, selection, summary, and email steps in order |
| `newsapp/sample_digest.py` | Loads the recorded sample articles and summaries from JSON |
| `data/last_summaries.json` | Recorded sample articles and Groq summaries for offline tests and replays |
| `scripts/send_sample_digest.py` | Previews or sends the recorded sample digest |
| `tests/` | Small unit tests for the logic above |

## Future ideas

- Add a plain-English reader interest profile so the Groq article selector can
  favour chosen topics, keywords, or sources once you have a feel for what you
  like reading in the digest.
