"""Tests for the change detection. They use a fake store and never call Gemini."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

import upload
from utils import content_hash


class FakeStore:
    """Keeps documents in memory and offers the client methods that sync() needs."""

    def __init__(self):
        self.docs = {}
        self.uploads = []
        self.broken = set()
        documents = SimpleNamespace(list=self.list, delete=self.delete)
        self.file_search_stores = SimpleNamespace(documents=documents)

    def list(self, parent, config):
        return list(self.docs.values())

    def delete(self, name, config):
        del self.docs[name]

    def upload(self, client, store, path):
        if path.name in self.broken:
            raise RuntimeError("upload failed")
        self.uploads.append(path.name)
        name = f"doc-{len(self.uploads)}"
        saved_hash = content_hash(path.read_text(encoding="utf-8"))
        metadata = [SimpleNamespace(key="content_hash", string_value=saved_hash)]
        self.docs[name] = SimpleNamespace(
            name=name, display_name=path.name, custom_metadata=metadata
        )
        return 1

    def names(self):
        return sorted(doc.display_name for doc in self.docs.values())


@pytest.fixture
def store(monkeypatch, tmp_path):
    fake = FakeStore()
    monkeypatch.setattr(upload, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(upload, "upload_file", fake.upload)
    return fake


def run(store, folder, files, **options):
    """Write the files, sync them, and return (names uploaded by this run, failed count)."""
    paths = []
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
        paths.append(folder / name)
    before = len(store.uploads)
    failed = upload.sync(store, "store", paths, **options)
    return sorted(store.uploads[before:]), failed


def test_unchanged_articles_are_skipped(store, tmp_path):
    files = {"1-a.md": "A", "2-b.md": "B"}
    assert run(store, tmp_path, files) == (["1-a.md", "2-b.md"], 0)
    assert run(store, tmp_path, files) == ([], 0)


def test_only_new_and_edited_articles_are_uploaded(store, tmp_path):
    run(store, tmp_path, {"1-a.md": "A", "2-b.md": "B"})
    uploaded, _ = run(store, tmp_path, {"1-a.md": "A", "2-b.md": "B edited", "3-c.md": "C"})
    assert uploaded == ["2-b.md", "3-c.md"]
    assert store.names() == ["1-a.md", "2-b.md", "3-c.md"]  # the old version of 2 is gone


def test_renamed_article_replaces_the_old_file(store, tmp_path):
    run(store, tmp_path, {"1-old-title.md": "# Old"})
    run(store, tmp_path, {"1-new-title.md": "# New"})
    assert store.names() == ["1-new-title.md"]


def test_failed_update_keeps_old_version_and_is_retried(store, tmp_path):
    run(store, tmp_path, {"1-a.md": "A"})
    store.broken = {"1-a.md"}
    assert run(store, tmp_path, {"1-a.md": "A edited"}) == ([], 1)
    assert store.names() == ["1-a.md"]
    store.broken = set()
    assert run(store, tmp_path, {"1-a.md": "A edited"}) == (["1-a.md"], 0)
    assert store.names() == ["1-a.md"]


def test_missing_state_file_is_rebuilt_from_the_store(store, tmp_path):
    run(store, tmp_path, {"1-a.md": "A"})
    upload.STATE_FILE.unlink()
    assert run(store, tmp_path, {"1-a.md": "A"}) == ([], 0)
    assert json.loads(upload.STATE_FILE.read_text()) == {"1": content_hash("A")}


def test_article_missing_from_the_store_is_uploaded_again(store, tmp_path):
    run(store, tmp_path, {"1-a.md": "A"})
    store.docs.clear()
    assert run(store, tmp_path, {"1-a.md": "A"}) == (["1-a.md"], 0)


def test_article_removed_from_the_help_center_is_deleted(store, tmp_path):
    files = {f"{i}-a.md": "A" for i in range(10, 20)}
    run(store, tmp_path, files)
    del files["15-a.md"]
    assert run(store, tmp_path, files, delete_missing=True) == ([], 0)
    assert store.names() == sorted(files)
    assert "15" not in json.loads(upload.STATE_FILE.read_text())


def test_missing_articles_are_kept_by_default(store, tmp_path):
    files = {f"{i}-a.md": "A" for i in range(10, 20)}
    run(store, tmp_path, files)
    run(store, tmp_path, {"10-a.md": "A"})  # like main.py --limit 1
    assert store.names() == sorted(files)


def test_nothing_is_deleted_when_too_many_articles_are_missing(store, tmp_path):
    files = {f"{i}-a.md": "A" for i in range(10, 20)}
    run(store, tmp_path, files)
    _, failed = run(store, tmp_path, {"10-a.md": "A"}, delete_missing=True)
    assert failed == 9
    assert store.names() == sorted(files)
