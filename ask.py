"""Ask OptiBot a question. It answers only from the uploaded articles."""

import argparse
import logging
import sys

from google import genai

from config import (
    ANSWER_ROUNDS,
    ANSWER_TIMEOUT_SECONDS,
    ARTICLE_URL_LABEL,
    CHAT_MODELS,
    DEFAULT_QUESTION,
    MAX_CITATIONS,
    META_ARTICLE_URL,
    SYSTEM_PROMPT,
)
from utils import create_gemini_client, get_or_create_store, setup_logging

log = logging.getLogger(__name__)


def get_cited_urls(interaction) -> list[str]:
    """Return the unique URLs of the articles that Gemini used for its answer."""
    urls = []
    for step in interaction.steps:
        if step.type != "model_output":
            continue
        for block in step.content:
            for citation in getattr(block, "annotations", None) or []:
                metadata = getattr(citation, "custom_metadata", None) or {}
                url = metadata.get(META_ARTICLE_URL)
                if url and url not in urls:
                    urls.append(url)
    return urls


def add_missing_citations(answer: str, urls: list[str]) -> str:
    """Add the "Article URL:" lines if the model forgot to write them itself."""
    if ARTICLE_URL_LABEL in answer or not urls:
        return answer
    lines = [f"{ARTICLE_URL_LABEL} {url}" for url in urls[:MAX_CITATIONS]]
    return answer + "\n\n" + "\n".join(lines)


def ask_model(client: genai.Client, model: str, store: str, question: str) -> str:
    """Send a question to one model with the File Search tool and return the cited answer."""
    interaction = client.interactions.create(
        model=model,
        system_instruction=SYSTEM_PROMPT,
        input=question,
        tools=[{"type": "file_search", "file_search_store_names": [store]}],
        generation_config={"thinking_level": "low"},  # faster, and enough for support questions
        timeout=ANSWER_TIMEOUT_SECONDS,
    )
    return add_missing_citations(interaction.output_text, get_cited_urls(interaction))


def ask(client: genai.Client, store: str, question: str) -> str:
    """Return the answer of the first model that responds, as a model is sometimes overloaded."""
    for model in CHAT_MODELS * ANSWER_ROUNDS:
        try:
            return ask_model(client, model, store, question)
        except Exception as error:
            log.warning("%s did not answer: %s", model, error)
    sys.exit("Gemini could not answer, please try again later.")


def parse_args() -> argparse.Namespace:
    """Read the command line options."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", default=DEFAULT_QUESTION)
    return parser.parse_args()


def main() -> None:
    """Ask the question from the command line and print the answer."""
    question = parse_args().question
    client = create_gemini_client(max_attempts=1)  # ask() moves on to another model instead
    store = get_or_create_store(client)
    log.info("Question: %s", question)
    print(f"\n{ask(client, store, question)}")


if __name__ == "__main__":
    setup_logging()
    main()
