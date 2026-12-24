# Docs Tick Sync

A small support chatbot. A daily job downloads the OptiSigns Help Center articles, converts them to Markdown and uploads the new and changed ones to a Gemini File Search store. The bot answers questions from those articles only.

## Setup

Needs Python 3.12 and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
pip install -r requirements.txt
cp .env.sample .env        # then put your key in .env
```

## Run locally

```bash
python main.py                                # scrape, then upload new and changed articles
python ask.py "How do I add a YouTube video?" # ask the bot
```

With Docker (runs once, then exits with code 0):

```bash
docker build -t docs-tick-sync .
docker run --rm -e API_KEY=your-key docs-tick-sync
```

Tests: `pip install -r requirements-dev.txt`, then `pytest`.

## How it works

- **Scrape:** `scraper.py` reads all articles from the Zendesk API and saves them as `articles/{id}-{slug}.md`. Headings, relative links, images and code blocks are kept; scripts, navigation and forms are removed. Examples: [docs/sample-articles](docs/sample-articles).
- **Detect changes:** each article's SHA-256 hash is compared with `state.json`. A new id is *added*, a different hash is *updated*, the same hash is *skipped*. An updated article is uploaded first and its old version deleted afterwards, so the bot always has a version to answer from.
- **Chunking:** 400 tokens per chunk with a 50-token overlap. That is about one section of an article (a heading and its steps), so search results stay focused, and the overlap keeps steps on a chunk border readable. The article URL is stored as metadata, so any chunk can be cited.
- **Chunk count:** Gemini does not return it, so the number in the log is an estimate based on text length.

## Daily job

GitHub Actions builds the Docker image and runs it every day at 11:37 UTC (18:37 in Vietnam), logs the `added / updated / skipped` counts and commits `state.json`. The key is stored in the `GEMINI_API_KEY` repository secret.

**Logs of the latest run:** https://github.com/Yahbini/docs-tick-sync/actions/workflows/daily.yml

## Sample answer

The AI Studio playground has no option to select a File Search store, so the assistant is a small app made in AI Studio (Build). It uses the required system prompt and the store filled by `main.py`; no files were uploaded by hand. `ask.py` asks the same store from the terminal.

![OptiBot in AI Studio answers "How do I add a YouTube video?"](docs/sample-answer-ai-studio.png)

## Limitations

- Articles deleted from the Help Center are not removed from the store yet.
- On the free tier Gemini is sometimes overloaded, so `ask.py` falls back to a second model.
