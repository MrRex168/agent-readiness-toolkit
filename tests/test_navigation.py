from pathlib import Path

import pytest

from agent_readiness.website import inspect_page


FIXTURES = Path(__file__).parent / "fixtures" / "navigation"


def navigation(html, url="https://example.com"):
    findings, links = inspect_page(html, url)
    return next(item for item in findings if item["id"] == "internal_navigation"), links


@pytest.mark.parametrize("fixture,url,count,name", [
    ("python-org", "https://www.python.org", 1, "python™"),
    ("react-dev", "https://react.dev", 1, "logo by @sawaratsuki1004"),
    ("books-to-scrape", "https://books.toscrape.com", 20, "A Light in the Attic"),
])
def test_reviewed_image_link_patterns(fixture, url, count, name):
    diagnostic, links = navigation((FIXTURES / f"{fixture}.html").read_text(encoding="utf-8"), url)
    assert diagnostic["status"] == "info"
    assert f"{count} image alt" in diagnostic["evidence"]
    assert "0 without a static label signal" in diagnostic["evidence"]
    assert len(links) == count and links[0][1] == name


def test_aria_references_text_and_title_fallback():
    result, links = navigation("""
        <span id="hidden-label" hidden>Documentation</span>
        <a href="/docs" aria-labelledby="missing hidden-label" aria-label="lower priority"></a>
        <a href="/support" aria-labelledby="missing" aria-label="Support"></a>
        <a href="/news" aria-label=" ">News</a>
        <a href="/archive" title="Archive"><img alt=" "></a>
    """)
    assert result["status"] == "info"
    assert [label for _, label in links] == ["Documentation", "Support", "News", "Archive"]


def test_decorative_and_hidden_images_do_not_label_link():
    result, links = navigation('<a href="/docs"><img alt=""><img aria-hidden="true" alt="Hidden"></a>')
    assert links == [("https://example.com/docs", "")]
    assert result["status"] == "fail"
    assert "1 without a static label signal" in result["evidence"]
    assert "https://example.com/docs" in result["evidence"]


def test_zero_links_is_an_explicit_static_gap():
    result, links = navigation('<div id="app"></div><script src="/app.js"></script>')
    assert not links
    assert result["status"] == "unknown"
    assert "Zero discoverable same-origin static navigation links" in result["evidence"]
    assert "Rendered navigation was not evaluated" in result["evidence"]
