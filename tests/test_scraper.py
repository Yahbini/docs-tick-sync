"""Tests for the HTML to Markdown conversion."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scraper import html_to_markdown as convert


def test_keeps_headings_code_and_relative_links():
    links = '<a href="/hc/2">Next</a> <a href="#top">Top</a>'
    markdown = convert(f"<h2>Setup</h2><p>{links}</p><pre>sudo reboot</pre>")
    assert "## Setup" in markdown
    assert "[Next](/hc/2) [Top](#top)" in markdown
    assert "```\nsudo reboot\n```" in markdown


def test_removes_scripts_navigation_and_empty_tags():
    html = '<nav>Menu</nav><script>x()</script><h2>&nbsp;</h2><a href="#top"></a><p>Text</p>'
    assert convert(html) == "Text"


def test_keeps_images_in_headings():
    assert convert('<h3><img src="/a.png" alt="A"></h3>') == "### ![A](/a.png)"


def test_embedded_videos_become_links():
    for tag in ("iframe", "video"):
        html = f'<{tag} src="//example.com/v"></{tag}>'
        assert convert(html) == "[Embedded video](https://example.com/v)"
