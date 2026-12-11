"""Versioned report metadata and validation shared by report consumers."""
import math
import re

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


def validate_report(report):
    if not isinstance(report, dict):
        raise ValueError("Report must be an object")
    if report.get("schema_version", 1) not in (1, SCHEMA_VERSION):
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
    if "coverage" not in before and "coverage" not in after:
        return True

    def evaluated(report):
        return {item["id"] for item in report["findings"] if item["status"] != "unknown"}

    return evaluated(before) == evaluated(after)


def render_report(report, output, *, label="Agent Readiness"):
    emit = markdown_text if output == "markdown" else safe_text
    coverage = report.get("coverage")
    if coverage is None or coverage["coverage_percent"] == 100:
        score = f"Legacy structural score: {report['score']}/100"
    else:
        score = (f"Evidence incomplete ({coverage['coverage_percent']}% coverage). "
                 f"Legacy structural score: {report['score']}/100 on observed evidence")
    if output == "markdown":
        lines = [f"# {emit(label)}", "", emit(score), ""]
    else:
        lines = [f"{label}: {score}"]
    if "assessment" in report:
        lines.append(f"Assessment: {emit(report['assessment'].replace('_', ' '))}")
    if report.get("scope"):
        lines.append(f"Pages sampled: {len(report['scope'])}")
    for item in report.get("diagnostics", []) + report["findings"]:
        detail = f"{emit(item['status'])} {emit(item['id'])}"
        if item.get("url"):
            detail += f" ({emit(item['url'])})"
        detail += f" — {emit(item['evidence'])}"
        if item.get("fix"):
            detail += f" Fix: {emit(item['fix'])}"
        lines.append(("- " if output == "markdown" else "  ") + detail)
    return "\n".join(lines)
