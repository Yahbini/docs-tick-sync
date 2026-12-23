"""Download the Help Center articles and save them as Markdown files."""

import argparse
import logging
import re
from dataclasses import dataclass
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from markdownify import ATX, markdownify

from config import (
    ARTICLE_URL_LABEL,
    ARTICLES_DIR,
    HEADING_TAGS,
    UNWANTED_TAGS,
    ZENDESK_API_URL,
    ZENDESK_PAGE_SIZE,
    ZENDESK_TIMEOUT_SECONDS,
)
from utils import setup_logging, slugify, write_text

log = logging.getLogger(__name__)


@dataclass
class Article:
    """One Help Center article, already converted to Markdown."""

    id: int
    title: str
    url: str
    updated_at: str
    markdown: str

    @property
    def filename(self) -> str:
        """File name in the form {id}-{slug}.md."""
        return f"{self.id}-{slugify(self.title)}.md"


def fetch_raw_articles(limit: int | None = None) -> list[dict]:
    """Download articles from the Zendesk API, page by page.

    Follows next_page until the last page, or until `limit` articles are collected.
    """
    raw_articles = []
    url = f"{ZENDESK_API_URL}?per_page={ZENDESK_PAGE_SIZE}"
    while url and (limit is None or len(raw_articles) < limit):
        response = requests.get(url, timeout=ZENDESK_TIMEOUT_SECONDS)
        response.raise_for_status()
        page = response.json()
        raw_articles.extend(page["articles"])
        log.info("Fetched page %s/%s", page["page"], page["page_count"])
        url = page["next_page"]
    return raw_articles[:limit]


def remove_unwanted_tags(soup: BeautifulSoup) -> None:
    """Delete scripts, navigation and other tags that are not article content."""
    for tag in soup(UNWANTED_TAGS):
        tag.decompose()


def replace_videos_with_links(soup: BeautifulSoup) -> None:
    """Turn embedded videos into normal links, because Markdown has no iframe or video."""
    for video in soup.find_all(["iframe", "video"]):
        if video.get("src"):
            link = soup.new_tag("a", href=video["src"])
            link.string = "Embedded video"
            video.replace_with(link)


def remove_empty_tags(soup: BeautifulSoup) -> None:
    """Delete headings and links with no text and no image, which would become "##" or "[](url)"."""
    for tag in soup(["a", *HEADING_TAGS]):
        if not tag.get_text(strip=True) and not tag.find("img"):
            tag.decompose()


def make_links_absolute(soup: BeautifulSoup, base_url: str) -> None:
    """Rewrite relative links and image paths so they also work outside the website."""
    for attribute in ("href", "src"):
        for tag in soup.find_all(attrs={attribute: True}):
            tag[attribute] = urljoin(base_url, tag[attribute].strip())


def clean_html(html: str, base_url: str) -> str:
    """Prepare the article HTML for the Markdown conversion."""
    soup = BeautifulSoup(html, "html.parser")
    remove_unwanted_tags(soup)
    replace_videos_with_links(soup)
    remove_empty_tags(soup)
    make_links_absolute(soup, base_url)
    return str(soup)


def html_to_markdown(html: str, base_url: str) -> str:
    """Convert article HTML to Markdown and tidy up the extra whitespace."""
    markdown = markdownify(
        clean_html(html, base_url),
        heading_style=ATX,
        bullets="-",
        keep_inline_images_in=[*HEADING_TAGS, "strong"],  # else images in headings are lost
        table_infer_header=True,  # most tables here have no <th>, so use their first row
    )
    markdown = markdown.replace("\xa0", " ")  # non-breaking spaces
    markdown = re.sub(r"[ \t]+$", "", markdown, flags=re.MULTILINE)  # trailing spaces
    return re.sub(r"\n{3,}", "\n\n", markdown).strip()  # repeated blank lines


def to_article(raw: dict) -> Article:
    """Convert one Zendesk record to an Article with the title and URL at the top."""
    title = raw["title"].strip()
    url = raw["html_url"]
    body = html_to_markdown(raw["body"], url)
    markdown = f"# {title}\n\n{ARTICLE_URL_LABEL} {url}\n\n{body}\n"
    return Article(raw["id"], title, url, raw["updated_at"], markdown)


def scrape(limit: int | None = None) -> list[Article]:
    """Download, convert and save the articles, skipping drafts and empty ones."""
    raw_articles = fetch_raw_articles(limit)
    articles = [to_article(raw) for raw in raw_articles if raw["body"] and not raw["draft"]]
    for article in articles:
        write_text(ARTICLES_DIR / article.filename, article.markdown)
    log.info("Saved %d articles to %s", len(articles), ARTICLES_DIR)
    return articles


def parse_args() -> argparse.Namespace:
    """Read the command line options."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="only fetch the first N articles (default: all)")
    return parser.parse_args()


if __name__ == "__main__":
    setup_logging()
    scrape(parse_args().limit)
