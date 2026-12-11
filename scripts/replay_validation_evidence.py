"""Verify a prior evidence bundle and compare offline report diagnostics."""

import json
from pathlib import Path
import sys

from agent_readiness.compare import compare
from agent_readiness.snapshot import snapshot_audit


def replay(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    summary = []
    for folder in sorted(source.iterdir()):
        if not (folder / "manifest.json").is_file():
            continue
        before = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        after = snapshot_audit(folder, profile=before["profile"], max_pages=before["audit_options"]["max_pages"],
                               crawler=before["audit_options"]["crawler"])
        if before["evidence_sha256"] != after["evidence_sha256"]:
            raise ValueError(f"Evidence fingerprint mismatch: {folder.name}")
        result = compare(before, after)
        navigation = next(item for item in after["diagnostics"] if item["id"] == "internal_navigation")
        detail = {
            "target": after["target"], "verified_hashes": len(after["evidence_sha256"]),
            "legacy_score_before": before["score"], "legacy_score_after": after["score"],
            "assessment": after["assessment"], "navigation": navigation,
            "legacy_changes": result["changes"], "diagnostic_changes": result["diagnostic_changes"],
        }
        summary.append(detail)
        (destination / f"{folder.name}.json").write_text(json.dumps(after, indent=2) + "\n", encoding="utf-8")
        message = json.dumps(detail, separators=(",", ":")).replace("%", "%25")
        print(f"::notice title=Offline navigation replay::{message}")
    if not summary:
        raise ValueError("No saved audits were found")
    (destination / "replay-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    replay(Path(sys.argv[1]), Path(sys.argv[2]))
