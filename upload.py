"""Upload new and changed Markdown files to a Gemini File Search store (our vector store)."""

import json
import logging
import math
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from google import genai

from config import (
    ARTICLE_URL_LABEL,
    CHARS_PER_TOKEN,
    DOCUMENTS_PAGE_SIZE,
    MAX_DELETE_RATIO,
    MAX_OVERLAP_TOKENS,
    MAX_TOKENS_PER_CHUNK,
    META_ARTICLE_ID,
    META_ARTICLE_URL,
    META_CONTENT_HASH,
    PARALLEL_UPLOADS,
    STATE_FILE,
    UPLOAD_POLL_SECONDS,
    UPLOAD_TIMEOUT_SECONDS,
)
from utils import content_hash, write_text

log = logging.getLogger(__name__)

CHUNKING_CONFIG = {
    "white_space_config": {
        "max_tokens_per_chunk": MAX_TOKENS_PER_CHUNK,
        "max_overlap_tokens": MAX_OVERLAP_TOKENS,
    }
}


@dataclass
class Changes:
    """Files sorted by what has to happen with them."""

    added: list[Path] = field(default_factory=list)
    updated: list[Path] = field(default_factory=list)
    skipped: list[Path] = field(default_factory=list)


def get_article_id(filename: str) -> str:
    """Return the id from '{id}-{slug}.md'. It stays the same when the title changes."""
    return filename.split("-", 1)[0]


def list_documents(client: genai.Client, store: str) -> dict[str, list]:
    """Return the documents in the store, grouped by article id."""
    documents = defaultdict(list)
    config = {"page_size": DOCUMENTS_PAGE_SIZE}
    for document in client.file_search_stores.documents.list(parent=store, config=config):
        documents[get_article_id(document.display_name)].append(document)
    return dict(documents)


def get_stored_hash(documents: list) -> str:
    """Return the hash saved with an article. Several copies count as changed, to clean them up."""
    if len(documents) != 1:
        return ""
    metadata = documents[0].custom_metadata or []
    return next((item.string_value for item in metadata if item.key == META_CONTENT_HASH), "")


def load_state(documents: dict[str, list]) -> dict[str, str]:
    """Return the hash of every uploaded article, by article id.

    Without a state file, the hashes come from the store. Articles that are no longer in the
    store are left out, so they are uploaded again.
    """
    if not STATE_FILE.exists():
        return {article_id: get_stored_hash(docs) for article_id, docs in documents.items()}
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {article_id: saved for article_id, saved in state.items() if article_id in documents}


def save_state(state: dict[str, str]) -> None:
    """Save the hashes, sorted so that git shows only real changes."""
    write_text(STATE_FILE, json.dumps(state, indent=2, sort_keys=True) + "\n")


def find_changes(paths: list[Path], state: dict[str, str]) -> Changes:
    """Compare the files with the hashes of the last run."""
    changes = Changes()
    for path in paths:
        saved_hash = state.get(get_article_id(path.name))
        if saved_hash is None:
            changes.added.append(path)
        elif saved_hash != content_hash(path.read_text(encoding="utf-8")):
            changes.updated.append(path)
        else:
            changes.skipped.append(path)
    return changes


def extract_article_url(text: str) -> str:
    """Read the URL from the "Article URL:" line of a Markdown file."""
    for line in text.splitlines():
        if line.startswith(ARTICLE_URL_LABEL):
            return line.removeprefix(ARTICLE_URL_LABEL).strip()
    raise ValueError(f'no "{ARTICLE_URL_LABEL}" line found')


def build_metadata(filename: str, text: str) -> list[dict]:
    """Build the metadata that Gemini stores with a document.

    Only the first chunk contains the "Article URL:" line. With the URL in the metadata,
    the bot can cite the article no matter which chunk it used.
    """
    return [
        {"key": META_ARTICLE_ID, "string_value": get_article_id(filename)},
        {"key": META_ARTICLE_URL, "string_value": extract_article_url(text)},
        {"key": META_CONTENT_HASH, "string_value": content_hash(text)},
    ]


def estimate_chunks(text: str) -> int:
    """Estimate the number of chunks from the text length, as the API does not return it."""
    tokens = len(text) / CHARS_PER_TOKEN
    new_tokens_per_chunk = MAX_TOKENS_PER_CHUNK - MAX_OVERLAP_TOKENS
    return max(1, math.ceil((tokens - MAX_OVERLAP_TOKENS) / new_tokens_per_chunk))


def wait_until_embedded(client: genai.Client, operation) -> None:
    """Wait for Gemini to finish embedding a file. Raises an error if it fails or takes too long."""
    deadline = time.monotonic() + UPLOAD_TIMEOUT_SECONDS
    while not operation.done:
        if time.monotonic() > deadline:
            raise TimeoutError("embedding took too long")
        time.sleep(UPLOAD_POLL_SECONDS)
        operation = client.operations.get(operation)
    if operation.error:
        raise RuntimeError(operation.error)


def upload_file(client: genai.Client, store: str, path: Path) -> int:
    """Upload and embed one Markdown file. Returns its estimated number of chunks."""
    text = path.read_text(encoding="utf-8")
    operation = client.file_search_stores.upload_to_file_search_store(
        file_search_store_name=store,
        file=path,
        config={
            "display_name": path.name,
            "mime_type": "text/markdown",
            "custom_metadata": build_metadata(path.name, text),
            "chunking_config": CHUNKING_CONFIG,
        },
    )
    wait_until_embedded(client, operation)
    return estimate_chunks(text)


def delete_documents(client: genai.Client, documents: list) -> None:
    """Delete documents and their chunks from the store."""
    for document in documents:
        client.file_search_stores.documents.delete(name=document.name, config={"force": True})


def replace_article(client: genai.Client, store: str, path: Path, old_documents: list) -> int:
    """Upload an article, then delete its old versions. Returns the estimated number of chunks.

    The upload comes first: if it fails, the bot can still answer from the old version.
    """
    chunks = upload_file(client, store, path)
    delete_documents(client, old_documents)
    return chunks


def try_replace_article(
    client: genai.Client, store: str, path: Path, old_documents: list
) -> int | None:
    """Replace one article and log the result. Returns None on failure, so others continue."""
    try:
        chunks = replace_article(client, store, path, old_documents)
    except Exception as error:
        log.error("Failed %s: %s", path.name, error)
        return None
    log.info("Embedded %s (~%d chunks)", path.name, chunks)
    return chunks


def find_missing(paths: list[Path], documents: dict[str, list]) -> list[str]:
    """Return the ids of articles that are in the store but no longer in the Help Center."""
    current_ids = {get_article_id(path.name) for path in paths}
    return sorted(documents.keys() - current_ids)


def delete_missing_articles(
    client: genai.Client, paths: list[Path], documents: dict[str, list]
) -> tuple[list[str], int]:
    """Delete articles that left the Help Center. Returns (deleted ids, failed count).

    If too many are missing, the Help Center API is probably broken, so nothing is deleted.
    """
    missing = find_missing(paths, documents)
    if len(missing) > MAX_DELETE_RATIO * len(documents):
        log.error("Not deleting %d of %d articles: too many", len(missing), len(documents))
        return [], len(missing)

    deleted = []
    for article_id in missing:
        name = documents[article_id][0].display_name
        try:
            delete_documents(client, documents[article_id])
        except Exception as error:
            log.error("Failed to delete %s: %s", name, error)
            continue
        log.info("Deleted %s", name)
        deleted.append(article_id)
    return deleted, len(missing) - len(deleted)


def sync(
    client: genai.Client, store: str, paths: list[Path], delete_missing: bool = False
) -> int:
    """Upload only the new and changed files. Returns the number of failed files.

    With delete_missing, articles that are not in `paths` are deleted from the store.
    A failed file keeps its old hash in the state, so the next run tries it again.
    """
    documents = list_documents(client, store)
    state = load_state(documents)
    changes = find_changes(paths, state)
    to_upload = changes.added + changes.updated

    def process(path: Path) -> int | None:
        old_documents = documents.get(get_article_id(path.name), [])
        return try_replace_article(client, store, path, old_documents)

    with ThreadPoolExecutor(max_workers=PARALLEL_UPLOADS) as pool:
        results = dict(zip(to_upload, pool.map(process, to_upload)))

    embedded = {path: chunks for path, chunks in results.items() if chunks is not None}
    for path in embedded:
        state[get_article_id(path.name)] = content_hash(path.read_text(encoding="utf-8"))
    failed = len(results) - len(embedded)

    deleted = []
    if delete_missing:
        deleted, failed_deletes = delete_missing_articles(client, paths, documents)
        failed += failed_deletes
        for article_id in deleted:
            state.pop(article_id, None)
    save_state(state)

    log.info("Embedded %d files, ~%d chunks (estimated)", len(embedded), sum(embedded.values()))
    log.info(
        "added=%d updated=%d skipped=%d deleted=%d failed=%d",
        sum(path in embedded for path in changes.added),
        sum(path in embedded for path in changes.updated),
        len(changes.skipped),
        len(deleted),
        failed,
    )
    return failed
