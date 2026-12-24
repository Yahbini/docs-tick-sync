"""Daily job: download the articles and upload the new and changed ones."""

import argparse
import sys

from config import ARTICLES_DIR
from scraper import scrape
from upload import sync
from utils import create_gemini_client, get_or_create_store, setup_logging


def parse_args() -> argparse.Namespace:
    """Read the command line options."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="only process the first N articles")
    return parser.parse_args()


def main() -> int:
    """Run the job once. Returns the process exit code."""
    limit = parse_args().limit
    client = create_gemini_client()
    articles = scrape(limit)
    store = get_or_create_store(client)
    paths = [ARTICLES_DIR / article.filename for article in articles]
    # With --limit most articles are missing on purpose, so nothing may be deleted.
    failed = sync(client, store, paths, delete_missing=limit is None)
    return 1 if failed else 0


if __name__ == "__main__":
    setup_logging()
    sys.exit(main())
