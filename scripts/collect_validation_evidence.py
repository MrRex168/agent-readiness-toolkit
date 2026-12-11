"""Capture bounded, reviewable public-site evidence for opt-in GitHub Actions runs.

This is a fixed-target maintainer utility, not a generic URL fetcher.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

import httpx

from agent_readiness.cli import get, guard
from agent_readiness.transport import Fetcher, USER_AGENT
from agent_readiness.snapshot import snapshot_audit
from agent_readiness.review import make_template
from agent_readiness.report import render_report

COHORT = {
    "https://www.python.org": "server-rendered",
    "https://react.dev": "JavaScript framework documentation",
    "https://weddingflow.app": "SaaS",
    "https://books.toscrape.com": "e-commerce sandbox",
    "https://petstore3.swagger.io": "API documentation sandbox",
}
API_SPECS = {
    "https://petstore3.swagger.io": "https://petstore3.swagger.io/api/v3/openapi.json",
}
# Keep the original collector targets available to existing callers.
TARGETS = (*COHORT, "https://www.djangoproject.com", "https://www.mozilla.org")
RESOURCES = {"index.html": "", "robots.txt": "/robots.txt", "sitemap.xml": "/sitemap.xml"}
MAX_BYTES = 1_000_000


class EvidenceFacts(HTMLParser):
    """Record source facts separately from the scanner and its check results."""

    def __init__(self):
        super().__init__()
        self.counts = dict.fromkeys(("title", "main", "h1", "links", "forms", "external_scripts"), 0)

    def handle_starttag(self, tag, attrs):
        if tag in ("title", "main", "h1"):
            self.counts[tag] += 1
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.counts["links"] += 1
        if tag == "form":
            self.counts["forms"] += 1
        if tag == "script" and attrs.get("src"):
            self.counts["external_scripts"] += 1


def source_facts(folder):
    parser = EvidenceFacts()
    parser.feed((folder / "index.html").read_text(encoding="utf-8"))
    facts = {"html_elements": parser.counts}
    spec_path = folder / "openapi.json"
    if spec_path.is_file():
        try:
            spec = json.loads(spec_path.read_text(encoding="utf-8"))
        except (ValueError, RecursionError):
            facts["openapi_json_parseable"] = False
        else:
            paths = spec.get("paths") if isinstance(spec, dict) else None
            facts["openapi_json_parseable"] = True
            facts["openapi_paths"] = len(paths) if isinstance(paths, dict) else None
    return facts


def collect_one(url: str, root: Path, client: httpx.Client | Fetcher) -> dict:
    """Capture normalized UTF-8 evidence for exact offline replay."""
    if url not in TARGETS:
        raise ValueError("Only reviewed, fixed public targets are allowed")
    if not isinstance(client, Fetcher):
        guard(url)
    folder = root / url.removeprefix("https://").replace(".", "_")
    folder.mkdir(parents=True, exist_ok=False)
    observed_at = datetime.now(timezone.utc).isoformat()
    record = {"target": url, "observed_at_utc": observed_at, "resources": {}, "status": "incomplete"}
    manifest = {"url": url, "sha256": {}}

    live = isinstance(client, Fetcher)
    record["category"] = COHORT.get(url, "legacy validation target")
    record["acquisition"] = {"method": "GET", "user_agent": USER_AGENT, "html_page_limit": 1,
                             "same_origin_redirects": True, "authenticated": False}
    resources = dict(RESOURCES)
    if url in API_SPECS:
        manifest["api_url"] = API_SPECS[url]
        resources["openapi.json"] = API_SPECS[url]

    for filename, suffix in resources.items():
        resource_url = urljoin(url, suffix) if suffix else url
        # The maintainer entry point uses the pinned, budgeted transport.
        if live:
            observed = client.fetch(resource_url)
            body, detail = observed.legacy()
            item = observed.metadata()
            if filename == "index.html" and observed.content_type not in (None, "text/html", "application/xhtml+xml"):
                body, detail = None, "Response is not HTML"
            if filename == "index.html" and isinstance(body, str):
                manifest["url"] = observed.final_url
        else:
            body, detail = get(client, resource_url)
            item = {"url": resource_url}
        item["result"] = detail
        item["observed_at_utc"] = datetime.now(timezone.utc).isoformat()
        if item.get("sha256"):
            item["response_sha256"] = item.pop("sha256")
        if isinstance(body, str):
            raw = body.encode("utf-8")
            if len(raw) > MAX_BYTES:
                item["result"] = "Decoded resource exceeds 1 MB"
            else:
                (folder / filename).write_bytes(raw)
                digest = hashlib.sha256(raw).hexdigest()
                manifest["sha256"][filename] = digest
                item["sha256"] = digest
                item["bytes"] = len(raw)
        elif filename != "index.html":
            match = re.fullmatch(r"HTTP ([45][0-9]{2})", detail)
            if match:
                manifest.setdefault("http_status", {})[filename] = int(match.group(1))
        record["resources"][filename] = item

    (folder / "collection.json").write_text(json.dumps(record, indent=2) + "\n")
    if not (folder / "index.html").is_file():
        record["status"] = "blocked"
        (folder / "collection.json").write_text(json.dumps(record, indent=2) + "\n")
        return record

    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    record["source_facts"] = source_facts(folder)
    report = snapshot_audit(folder, profile="api" if url in API_SPECS else "website")
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    (folder / "report.md").write_text(render_report(report, "markdown", label="Offline evidence audit") + "\n")
    review = make_template(report)
    review["evidence_sha256"] = report["evidence_sha256"]
    review["diagnostic_review"] = {
        item["identity"]: {"check": item["id"], "url": item["url"], "expected": None, "evidence_notes": None}
        for item in report["diagnostics"]
    }
    (folder / "review.json").write_text(json.dumps(review, indent=2) + "\n")
    record["assessment"] = report["assessment"]
    record["legacy_score"] = report["score"]
    record["coverage"] = report["coverage"]
    record["scope"] = report["scope"]
    record["failed_checks"] = [item["id"] for item in report["findings"] if item["status"] == "fail"]
    record["unknown_checks"] = [item["id"] for item in report["findings"] if item["status"] == "unknown"]
    record["failed_diagnostics"] = [item["id"] for item in report["diagnostics"] if item["status"] == "fail"]
    record["unknown_diagnostics"] = [item["id"] for item in report["diagnostics"] if item["status"] == "unknown"]
    record["status"] = "candidate"
    (folder / "collection.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def main() -> None:
    root = Path("audit-results")
    root.mkdir(exist_ok=True)
    results = []
    for target in COHORT:
        try:
            results.append(collect_one(target, root, Fetcher(max_requests=10)))
        except (OSError, ValueError, httpx.HTTPError) as exc:
            results.append({"target": target, "status": "error", "error": str(exc)})
    (root / "summary.json").write_text(json.dumps({
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "results": results,
        "note": "Candidate observations only; independent review required. Raw evidence may be copyrighted.",
    }, indent=2) + "\n")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for record in results:
            # Expose collection outcomes in run annotations, even when the
            # artifact storage endpoint is unavailable to the reviewer.
            summary = {key: record[key] for key in (
                "target", "category", "observed_at_utc", "status", "assessment",
                "legacy_score", "coverage", "scope", "source_facts", "failed_checks",
                "unknown_checks", "failed_diagnostics", "unknown_diagnostics",
            ) if key in record}
            summary["resources"] = {
                filename: {key: item[key] for key in ("status", "sha256", "response_sha256")
                           if key in item}
                for filename, item in record.get("resources", {}).items()
            }
            message = json.dumps(summary, separators=(",", ":")).replace("%", "%25")
            print(f"::notice title=Release validation evidence::{message}")
    print("Collected", sum(r["status"] == "candidate" for r in results), "candidate audit(s)")
    for item in results:
        print(item["target"], item["status"])


if __name__ == "__main__":
    main()
