"""Entry point for the NewsApp command-line program."""

from newsapp.Pipeline.pipeline import run_digest


def main() -> None:
    """Run the news digest: fetch, select, summarize, and email articles."""
    run_digest()


if __name__ == "__main__":
    main()
