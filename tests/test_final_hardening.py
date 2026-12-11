import json

import pytest
from typer.testing import CliRunner

from agent_readiness.cli import app
from agent_readiness.compare import compare
from agent_readiness.core import evaluate
from agent_readiness.snapshot import snapshot_audit
from agent_readiness.transport import Observation
from agent_readiness.website import diagnostic

URL = "https://example.com"
HTML = '<html lang="en"><title>Fixture</title><meta name="description" content="Fixture"><script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage"}</script><main></main></html>'


def test_page_changes_pair_by_identity_and_support_old_draft():
    first = diagnostic("readable_content", "fail", URL + "/a", "empty")
    second = diagnostic("readable_content", "pass", URL + "/b", "readable")
    base = {"target": URL, "profile": "website", "findings": [], "score": 100}
    old = {**base, "diagnostics": [{key: value for key, value in first.items() if key != "identity"}, second]}
    new = {**base, "diagnostics": [second, diagnostic("readable_content", "pass", URL + "/a", "readable")]}
    changes = compare(old, new)["diagnostic_changes"]
    assert len(changes) == 1
    assert changes[0]["url"] == URL + "/a" and changes[0]["kind"] == "fixed"
    assert first["identity"] != second["identity"]
    with pytest.raises(ValueError, match="duplicate diagnostic"):
        compare({**old, "diagnostics": [first, first]}, new)


@pytest.mark.parametrize("output", ["terminal", "markdown"])
def test_comparison_hides_unaligned_delta(output, tmp_path):
    base = {"target": URL, "profile": "website", "findings": [], "score": 20}
    before, after = tmp_path / "before.json", tmp_path / "after.json"
    before.write_text(json.dumps(base))
    after.write_text(json.dumps({**base, "score": 100, "scope": [URL]}))
    result = CliRunner().invoke(app, ["compare", str(before), str(after), "--output", output])
    assert result.exit_code == 0
    assert "Legacy score change unavailable" in result.output
    assert "100" not in result.output and "Δ" not in result.output


@pytest.mark.parametrize("status,expected", [(404, "fail"), (410, "fail"), (403, "unknown"), (429, "unknown"), (503, "unknown")])
def test_http_failure_has_same_meaning_in_transport_and_snapshot(tmp_path, status, expected):
    manifest = {"url": URL, "http_status": {"sitemap.xml": status}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    (tmp_path / "index.html").write_text(HTML)
    observation = Observation(URL + "/sitemap.xml", URL + "/sitemap.xml", f"HTTP {status}", status)
    def fetch(url):
        if url == URL:
            return HTML, "HTTP 200"
        if url.endswith("/sitemap.xml"):
            return observation.legacy()
        return None, "Not supplied"
    live = evaluate(URL, fetch=fetch)
    offline = snapshot_audit(tmp_path)
    for report in (live, offline):
        finding = next(item for item in report["findings"] if item["id"] == "sitemap")
        assert finding["status"] == expected and f"HTTP {status}" in finding["evidence"]
    assert offline["coverage"] == live["coverage"]


def test_perfect_legacy_score_renders_findings_first(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({"url": URL}))
    (tmp_path / "index.html").write_text(HTML)
    (tmp_path / "robots.txt").write_text("User-agent: *\nDisallow: /")
    (tmp_path / "sitemap.xml").write_text("<urlset/>")
    result = CliRunner().invoke(app, ["snapshot", str(tmp_path), "--output", "terminal"])
    assert result.exit_code == 0
    assert result.output.index("Assessment: Issues observed") < result.output.index("Snapshot score: 100/100")
    assert "does not establish agent readiness" in result.output


def test_invalid_advertised_openapi_url_does_not_abort():
    html = HTML + '<link href="https://[broken/openapi.json">'
    report = evaluate(URL, profile="api", fetch=lambda url: (html, "HTTP 200") if url == URL else (None, "Unavailable"))
    assert next(item for item in report["findings"] if item["id"] == "openapi")["status"] == "unknown"
