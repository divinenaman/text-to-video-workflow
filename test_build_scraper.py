"""Behavior tests for baasha_pipeline.build_scraper on a real headless browser."""

import pytest

from baasha_pipeline import build_scraper

PAGE = """<!DOCTYPE html><html><head><script>window.headRan = true;</script></head>
<body><ul id="v">
  <li data-src="a.mp4">first clip</li>
  <li data-src="b.mp4">second clip</li>
</ul><p>{filler}</p></body></html>"""

SCRAPER = """
window.scraperData = {
  onloadComplete: () => true,
  nextPage: () => null,
  fetchContent: () => Array.from(document.querySelectorAll('#v li')).map(
    (li) => ({video_link: li.dataset.src, desp: li.textContent.trim()})
  ),
};
"""


@pytest.fixture
def page_url(tmp_path):
    f = tmp_path / "page.html"
    f.write_text(PAGE.format(filler="x" * 6000))
    return f.as_uri()


def test_fetch_and_clean_html_returns_truncated_body(page_url):
    html = build_scraper.fetch_and_clean_html(page_url, timeout=0)
    assert 'data-src="a.mp4"' in html
    assert "<script>" not in html  # body only, head scripts excluded
    assert len(html) == 5000


def test_run_scraper_executes_generated_script(page_url):
    result = build_scraper.run_scraper(page_url, SCRAPER, pages=1)
    assert result == [
        [
            {"video_link": "a.mp4", "desp": "first clip"},
            {"video_link": "b.mp4", "desp": "second clip"},
        ]
    ]


def test_unreachable_page_still_returns_html():
    # navigation errors are logged, not raised; the blank page is scraped
    html = build_scraper.fetch_and_clean_html("http://127.0.0.1:9/", timeout=0)
    assert isinstance(html, str)
