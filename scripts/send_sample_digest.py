"""Previews or sends the recorded sample digest without browser or Groq calls."""

import argparse

from newsapp.Email.emailer import (
    build_email_subject,
    build_html_body,
    send_digest_email,
)
from newsapp.sample_digest import load_sample_digest


def main() -> None:
    """Print the sample email, or send it when --send is given."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--send",
        action="store_true",
        help="Send the sample digest through Gmail SMTP instead of previewing it.",
    )
    args = parser.parse_args()

    articles, summaries = load_sample_digest()
    if args.send:
        send_digest_email(articles, summaries)
        return

    print(f"Subject: {build_email_subject()}")
    print("Preview only; pass --send to send this email.\n")
    print(build_html_body(articles, summaries))


if __name__ == "__main__":
    main()
