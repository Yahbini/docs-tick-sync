# Docs Tick Sync

A support chatbot that answers only from the OptiSigns Help Center. A daily job converts the articles to Markdown and uploads the new and changed ones to a Gemini File Search store.

## Setup

Needs Python 3.12 and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
pip install -r requirements.txt
cp .env.sample .env        # then put your key in .env
```

## Run locally

```bash
python main.py                                 # scrape, then upload new and changed articles
python ask.py "How do I add a YouTube video?"  # ask the bot
pip install -r requirements-dev.txt && pytest  # tests

# Docker: runs once, then exits with code 0
docker build -t docs-tick-sync .
docker run --rm -e API_KEY=your-key docs-tick-sync
```

## How it works

- **Scrape:** `scraper.py` reads all articles from the Zendesk API and saves them as `articles/{id}-{slug}.md`. Headings, relative links, images and code blocks are kept; navigation, scripts and forms are removed. Examples: [docs/sample-articles](docs/sample-articles).
- **Detect changes:** each article's SHA-256 hash is compared with `state.json`. A new id is *added*, a different hash is *updated*, the same hash is *skipped*. Only added and updated articles are uploaded.
- **Chunking:** 400 tokens per chunk with a 50-token overlap. That is about one section of an article, so search results stay focused, and the overlap keeps steps on a chunk border readable. The article URL is stored as metadata, so any chunk can be cited. Gemini does not return the chunk count, so the log shows an estimate.

## Daily job

GitHub Actions builds the Docker image and runs it every day at 11:37 UTC (18:37 in Vietnam), logs the `added / updated / skipped` counts and commits `state.json`. The key is a repository secret.

**Logs of the latest run:** https://github.com/Yahbini/docs-tick-sync/actions/workflows/daily.yml

## Sample answer

The AI Studio playground has no option to select a File Search store, so the assistant is a small app made in AI Studio (Build). It uses the required system prompt and the store filled by `main.py`.

<img src="docs/sample-answer-ai-studio.png" width="600" alt="OptiBot in AI Studio answers: How do I add a YouTube video?">

## Limitations

- Articles deleted from the Help Center are not removed from the store yet.
- On the free tier Gemini is sometimes overloaded, so `ask.py` falls back to a second model.
