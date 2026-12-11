import json

from typer.testing import CliRunner

from agent_readiness.cli import app
from agent_readiness.compare import compare
from agent_readiness.core import evaluate
from agent_readiness.gates import gate_report
from agent_readiness.openapi import contract_diagnostics
from agent_readiness.robots import robots_access

SEED = "https://example.com/"
HTML = '<html lang="en"><title>Demo</title><main><h1>Public guide</h1></main></html>'


def test_partial_score_is_not_comparable_or_gate_eligible():
    def report(sitemap):
        resources = {SEED: (HTML, "ok"), SEED + "sitemap.xml": sitemap}
        return evaluate(SEED, fetch=lambda url: resources.get(url, (False, "HTTP 404")))

    before = report((False, "HTTP 404"))
    after = report((None, "Unavailable"))
    result = compare(before, after)
    assert after["score"] > before["score"]
    assert after["coverage"]["coverage_percent"] < 100
    assert result["comparable"] is False and result["comparable_delta"] is None
    assert gate_report(after, min_score=0)


def test_robots_prefers_specific_agent_and_longest_rule():
    body = """User-agent: *
Disallow: /
User-agent: ExampleBot
Disallow: /docs
Allow: /docs/public$
"""
    assert robots_access(body, "ExampleBot", SEED + "docs/public")["allowed"]
    assert not robots_access(body, "ExampleBot", SEED + "docs/public/more")["allowed"]
    assert not robots_access(body, "OtherBot", SEED + "docs/public")["allowed"]


def test_snapshot_samples_in_scope_links_and_describes_forms(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({"url": SEED, "pages": {"page-1.html": "/help"}}))
    (tmp_path / "index.html").write_text(HTML + '<a href="/help">Help</a><a href="https://other.example">External</a>')
    (tmp_path / "robots.txt").write_text("User-agent: *\nAllow: /")
    (tmp_path / "page-1.html").write_text('<main>Help<form action="/submit" method="post"><input name="email"></form></main>')
    response = CliRunner().invoke(app, ["snapshot", str(tmp_path), "--max-pages", "3"])
    assert response.exit_code == 0, response.output
    result = json.loads(response.output)
    assert result["scope"] == [SEED, SEED + "help"]
    assert any(item["id"] == "static_actions" and item["status"] == "fail" for item in result["diagnostics"])
    assert not any("submit" in url for url in result["scope"])


def test_openapi_contract_reports_gaps_at_operation_and_reference():
    raw = json.dumps({
        "openapi": "3.1.1", "info": {"title": "API", "version": "1"},
        "paths": {"/items/{item}": {"get": {
            "security": [{"apiKey": []}], "responses": {},
        }}},
        "components": {"schemas": {"Item": {"$ref": "#/components/schemas/Missing"}}},
    })
    result = contract_diagnostics(raw)
    assert result["operations"] == 1
    assert result["issue_counts"] == {
        "missing_operation_description": 1, "missing_responses": 1,
        "missing_required_path_parameter": 1, "undefined_security_scheme": 1,
        "unresolved_local_reference": 1,
    }
