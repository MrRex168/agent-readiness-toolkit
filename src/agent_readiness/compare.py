"""Compare two saved JSON audit reports. No network requests required."""
from __future__ import annotations

import json
from pathlib import Path

import typer

from .report import comparable, index_diagnostics, markdown_text, safe_text, validate_report

app = typer.Typer(add_completion=False)


def status_changes(old, new):
    changes = []
    for key in sorted(old.keys() | new.keys()):
        before, after = old.get(key, {}), new.get(key, {})
        prior, current = before.get("status", "missing"), after.get("status", "missing")
        if prior == current:
            continue
        kind = {("fail", "pass"): "fixed", ("pass", "fail"): "regressed"}.get((prior, current), "changed")
        item = {"id": (after or before)["id"], "before": prior, "after": current,
                "kind": kind, "evidence": after.get("evidence", "")}
        if "url" in (after or before):
            item.update(identity=key, url=(after or before)["url"])
        changes.append(item)
    return changes


def compare(before: dict, after: dict) -> dict:
    old = {item["id"]: item for item in validate_report(before)}
    new = {item["id"]: item for item in validate_report(after)}
    if before["target"] != after["target"] or before["profile"] != after["profile"]:
        raise ValueError("Reports must have the same target and profile")
    oldscore, newscore = before.get("score"), after.get("score")
    delta = newscore - oldscore if oldscore is not None and newscore is not None else None
    aligned = comparable(before, after)
    return {
        "target": before["target"], "profile": before["profile"], "comparable": aligned,
        "comparable_delta": delta if aligned else None,
        "before_score": oldscore, "after_score": newscore, "delta": delta,
        "changes": status_changes(old, new),
        "diagnostic_changes": status_changes(index_diagnostics(before), index_diagnostics(after)),
        "warning": "The legacy JSON delta is descriptive. Use comparable_delta for aligned scores.",
    }


@app.command()
def reports(before: Path, after: Path, output: str = "terminal"):
    """Compare two saved JSON reports from the same website and profile."""
    if output not in ("terminal", "markdown", "json"):
        raise typer.BadParameter("output must be terminal, json or markdown")
    try:
        if before.stat().st_size > 2_000_000 or after.stat().st_size > 2_000_000:
            raise ValueError("Report exceeds 2 MB")
        result = compare(json.loads(before.read_text()), json.loads(after.read_text()))
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        typer.echo(f"Comparison error: {safe_text(exc)}", err=True)
        raise typer.Exit(2) from exc
    if output == "json":
        typer.echo(json.dumps(result, indent=2))
        return

    emit = markdown_text if output == "markdown" else safe_text
    if output == "markdown":
        typer.echo(f"# Audit comparison: {emit(result['target'])}\n")
    if result["comparable_delta"] is None:
        typer.echo("Legacy score change unavailable. Evidence scope, coverage, or methodology differs, or a score is missing.")
    else:
        typer.echo(f"Legacy structural score: {result['before_score']} → {result['after_score']} (Δ {result['comparable_delta']})")
    for name, changes in (("Page diagnostics", result["diagnostic_changes"]), ("Legacy checks", result["changes"])):
        typer.echo(f"\n{name}")
        if not changes:
            typer.echo("No check status changes.")
        for item in changes:
            location = f" ({emit(item['url'])})" if "url" in item else ""
            typer.echo(f"- {emit(item['kind'])} {emit(item['id'])}{location}: {emit(item['before'])} → {emit(item['after'])}")
