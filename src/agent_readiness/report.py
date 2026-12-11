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
    return all(before.get(key) == after.get(key) for key in (
        "methodology_version", "source", "scope", "audit_options",
        "coverage",
    )) if "coverage" not in before and "coverage" not in after else (
        all(before.get(key) == after.get(key) for key in (
            "methodology_version", "source", "scope", "audit_options",
        ))
        and (before.get("coverage") or {}).get("coverage_percent")
        == (after.get("coverage") or {}).get("coverage_percent")
        and {item["id"] for item in before["findings"] if item["status"] != "unknown"}
        == {item["id"] for item in after["findings"] if item["status"] != "unknown"}
    )
