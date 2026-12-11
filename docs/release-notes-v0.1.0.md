# Agent Readiness Toolkit v0.1.0

[Published v0.1.0 release](https://github.com/MrRex168/agent-readiness-toolkit/releases/tag/v0.1.0). For the current install instructions, see the [README](../README.md#quick-start).

Agent Readiness Toolkit is a read-only Python CLI that checks observable machine-readability signals on websites and API documentation. It reports evidence and suggested fixes instead of claiming to predict AI-agent behavior.

## Included

- Website and API evidence checks
- Terminal, JSON and Markdown reports
- CI score and required-check gates
- Before/after report comparison
- Offline snapshots with SHA-256 evidence fingerprints
- Independent review templates and benchmark agreement checks

## Important limits

Live URL scanning is **not suitable for multi-tenant hosted use** because DNS resolution is not pinned to the screened address. Results do not prove AI search ranking, agent compatibility or successful transactions. A limited three-site evidence review is documented in [validation results](validation-results-v0.1.0.md). This is not a representative accuracy benchmark or external certification.

Python 3.10+; MIT licensed.
