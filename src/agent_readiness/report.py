"""Versioned report metadata and validation shared by report consumers."""
import hashlib
import math
import re
from urllib.parse import urlsplit

SCHEMA_VERSION = 2
METHODOLOGY_VERSION = "0.2"
STATUSES = {"pass", "fail", "unknown"}
CAPABILITIES = {
    "metadata": {"title", "description", "language"},
    "content_structure": {"main"},
    "discovery_files": {"robots", "sitemap"},
    "structured_data": {"jsonld"},
    "api_document": {"openapi"},
}


def evidence_summary(findings):
    total = sum(item["weight"] for item in findings)
    observed = sum(item["weight"] for item in findings if item["status"] != "unknown")
    passed = sum(item["weight"] for item in findings if item["status"] == "pass")
    return {
        "applicable_weight": total,
        "observed_weight": observed,
        "coverage_percent": round(100 * observed / total, 1) if total else None,
        "observed_quality": round(100 * passed / observed) if observed else None,
    }


def report_metadata(findings):
    coverage = evidence_summary(findings)
    return {
        "schema_version": SCHEMA_VERSION,
        "methodology_version": METHODOLOGY_VERSION,
        "coverage": coverage,
        "confidence": "complete" if coverage["coverage_percent"] == 100 else "partial",
        "capabilities": {
            name: evidence_summary(items)
            for name, ids in CAPABILITIES.items()
            if (items := [item for item in findings if item["id"] in ids])
        },
    }


def diagnostic_identity(check_id, url):
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    authority = f"[{host}]" if ":" in host else host
    if parsed.port not in (None, 443):
        authority += f":{parsed.port}"
    canonical = parsed._replace(netloc=authority, path=parsed.path or "/", query="", fragment="").geturl()
    return f"{check_id}:{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"


def index_diagnostics(report):
    diagnostics = report.get("diagnostics", [])
    if not isinstance(diagnostics, list):
        raise ValueError("Report diagnostics must be a list")
    indexed = {}
    for item in diagnostics:
        if (not isinstance(item, dict) or not isinstance(item.get("id"), str)
                or not item["id"] or item.get("status") not in (*STATUSES, "info")
                or not isinstance(item.get("url"), str)):
            raise ValueError("Invalid diagnostic finding")
        url = urlsplit(item["url"])
        if url.scheme != "https" or not url.hostname:
            raise ValueError("Invalid diagnostic URL")
        identity = diagnostic_identity(item["id"], item["url"])
        if item.get("identity", identity) != identity or identity in indexed:
            raise ValueError("Invalid or duplicate diagnostic identity")
        indexed[identity] = item
    return indexed


def validate_report(report):
    if not isinstance(report, dict):
        raise ValueError("Report must be an object")
    if type(report.get("schema_version", 1)) is not int or report.get("schema_version", 1) not in (1, SCHEMA_VERSION):
        raise ValueError("Unsupported report schema version")
    if not isinstance(report.get("target"), str) or report.get("profile") not in ("website", "api"):
        raise ValueError("Report requires target and supported profile")
    for key in ("audit_options", "coverage"):
        if key in report and not isinstance(report[key], dict):
            raise ValueError(f"Report {key} must be an object")
    findings = report.get("findings")
    if not isinstance(findings, list):
        raise ValueError("Report findings must be a list")
    ids = set()
    for item in findings:
        if not isinstance(item, dict):
            raise ValueError("Finding must be an object")
        key = item.get("id")
        if not isinstance(key, str) or not key or key in ids or item.get("status") not in tuple(STATUSES):
            raise ValueError("Invalid or duplicate finding identifier/status")
        ids.add(key)
    score = report.get("score")
    if score is not None and (type(score) not in (int, float) or not 0 <= score <= 100 or not math.isfinite(score)):
        raise ValueError("Invalid report score")
    scope = report.get("scope", [])
    if not isinstance(scope, list) or not all(isinstance(url, str) for url in scope):
        raise ValueError("Report scope must be a list of URLs")
    index_diagnostics(report)
    return findings


def safe_text(value):
    """Render a single line with no embedded terminal controls."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", " ", str(value))


def markdown_text(value):
    return re.sub(r"([\\|`*_{}\[\]<>!~&])", r"\\\1", safe_text(value))


def comparable(before, after):
    context_fields = ("methodology_version", "source", "scope", "audit_options")
    if any(before.get(key) != after.get(key) for key in context_fields):
        return False
    if any((report.get("audit_options") or {}).get("query_redacted") for report in (before, after)):
        return False
    if ("coverage" in before) != ("coverage" in after):
        return False

    def evaluated(report):
        return {item["id"]: item.get("weight") for item in report["findings"] if item["status"] != "unknown"}

    return evaluated(before) == evaluated(after)


def render_report(report, output, *, label="Agent Readiness", score_label="Legacy structural score"):
    emit = markdown_text if output == "markdown" else safe_text
    coverage = report.get("coverage")
    score = f"{score_label}: {report['score']}/100"
    if score_label != "Legacy structural score":
        score += " (legacy structural score)"
    lines = [f"# {emit(label)}", ""] if output == "markdown" else [label]
    assessments = {
        "issues_observed": "Issues observed",
        "incomplete": "Incomplete evidence",
        "observed_checks_pass": "Observed checks pass within sampled scope",
    }
    assessment = report.get("assessment")
    if assessment in assessments:
        lines.append(f"Assessment: {assessments[assessment]}")
        lines.append("This audit does not establish agent readiness or task success.")
    if coverage is not None:
        lines.append(f"Weighted evidence coverage: {coverage['coverage_percent']}%")
    counts = report.get("diagnostic_counts")
    if counts:
        lines.append(f"Page diagnostics: {counts['fail']} failed, {counts['unknown']} unknown")
    if report.get("scope"):
        lines.append(f"Pages sampled: {len(report['scope'])}")
    lines.extend((emit(score), ""))
    for item in report.get("diagnostics", []) + report["findings"]:
        detail = f"{emit(item['status'])} {emit(item['id'])}"
        if item.get("url"):
            detail += f" ({emit(item['url'])})"
        detail += f" — {emit(item['evidence'])}"
        if item.get("fix"):
            detail += f" Fix: {emit(item['fix'])}"
        lines.append(("- " if output == "markdown" else "  ") + detail)
    return "\n".join(lines)
