"""Tests for the HTML to Markdown conversion."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scraper import html_to_markdown

BASE_URL = "https://example.com/hc/articles/1"


def convert(html):
    return html_to_markdown(html, BASE_URL)


def test_keeps_headings_code_and_makes_links_absolute():
    markdown = convert('<h2>Setup</h2><p><a href="/hc/2">Next</a></p><pre>sudo reboot</pre>')
    assert "## Setup" in markdown
    assert "[Next](https://example.com/hc/2)" in markdown
    assert "```\nsudo reboot\n```" in markdown


def test_removes_scripts_navigation_and_empty_tags():
    html = '<nav>Menu</nav><script>x()</script><h2>&nbsp;</h2><a href="#top"></a><p>Text</p>'
    assert convert(html) == "Text"


def test_keeps_images_in_headings():
    assert convert('<h3><img src="/a.png" alt="A"></h3>') == "### ![A](https://example.com/a.png)"


def test_embedded_videos_become_links():
    for tag in ("iframe", "video"):
        html = f'<{tag} src="https://example.com/v"></{tag}>'
        assert convert(html) == "[Embedded video](https://example.com/v)"
