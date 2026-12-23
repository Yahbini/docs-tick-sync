"""Helper functions shared by the scripts."""

import hashlib
import logging
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from config import EMBEDDING_MODEL, ENV_FILE, GEMINI_MAX_ATTEMPTS, MAX_SLUG_LENGTH, STORE_NAME

log = logging.getLogger(__name__)


def setup_logging() -> None:
    """Send log messages to stdout, where Docker and the hosting platform collect them."""
    # Windows may default to cp1252, which crashes on characters such as "→".
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        stream=sys.stdout,
    )
    # These libraries log every HTTP request, which hides our own messages.
    for name in ("httpx2", "google_genai"):
        logging.getLogger(name).setLevel(logging.WARNING)


def slugify(text: str) -> str:
    """Turn a title into a safe file name: 'How to Use Apps?' -> 'how-to-use-apps'."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower())
    return slug[:MAX_SLUG_LENGTH].strip("-")


def write_text(path: Path, text: str) -> None:
    """Write a UTF-8 file and create its folder if needed.

    Always uses LF line endings, so the content hash is the same on Windows and Linux.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def content_hash(text: str) -> str:
    """Return the SHA-256 hash of a text, used to detect changed articles."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def create_gemini_client(max_attempts: int = GEMINI_MAX_ATTEMPTS) -> genai.Client:
    """Create a Gemini client that tries each request up to `max_attempts` times.

    The API key comes from the GEMINI_API_KEY or API_KEY environment variable, or from .env
    when running locally. The program stops with a clear message if the key is missing.
    """
    load_dotenv(ENV_FILE)
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("API_KEY")
    if not api_key:
        sys.exit("API key is missing. Set GEMINI_API_KEY in .env or as an environment variable.")
    retry = types.HttpRetryOptions(attempts=max_attempts, initial_delay=2, max_delay=30)
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(retry_options=retry))


def get_or_create_store(client: genai.Client) -> str:
    """Return the resource name of our File Search store, creating the store on first use.

    Gemini allows several stores with the same display name, so always look before creating.
    """
    for store in client.file_search_stores.list():
        if store.display_name == STORE_NAME:
            log.info("Reusing store %s", store.name)
            return store.name
    config = {"display_name": STORE_NAME, "embedding_model": EMBEDDING_MODEL}
    store = client.file_search_stores.create(config=config)
    log.info("Created store %s", store.name)
    return store.name
