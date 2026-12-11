# Agent Readiness Toolkit

**Audit what AI crawlers and tools can discover in your website's HTML and OpenAPI docs.**

Agent Readiness Toolkit is a free, open-source Python CLI for website owners, developers, and technical SEO teams. It shows where crawlers are blocked, which content and links are visible in the initial HTML, and what your OpenAPI contract exposes. Each report includes evidence, coverage, and suggested fixes. Compare reports after a change or add checks to CI.

[![Release v0.2.0](https://img.shields.io/badge/release-v0.2.0-blue)](https://github.com/MrRex168/agent-readiness-toolkit/releases/tag/v0.2.0) [![CI](https://github.com/MrRex168/agent-readiness-toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/MrRex168/agent-readiness-toolkit/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**Runs locally with no API key, LLM, or hosted service.** Results describe static evidence within the sampled scope. Crawler access, rendered navigation, and successful agent tasks are distinct outcomes.

## Quick start

Requires Python 3.10 or newer and Git. Run these commands in a Python virtual environment and replace the example URL with a public HTTPS site you can audit.

```sh
python -m pip install "git+https://github.com/MrRex168/agent-readiness-toolkit.git@v0.2.0"
agent-readiness scan https://example.com --output markdown
```

For an API audit, use the API profile with a same-host OpenAPI JSON URL:

```sh
agent-readiness scan https://api.example.com --profile api \
  --api-url https://api.example.com/openapi.json --output json
```

## Try the offline demo

With the CLI installed, fetch the release's synthetic fixtures and audit two pages:

```sh
git clone --branch v0.2.0 --depth 1 https://github.com/MrRex168/agent-readiness-toolkit.git
cd agent-readiness-toolkit
agent-readiness snapshot examples/demo-site --max-pages 2 --output terminal
```

**Verified v0.2.0 result**

```text
Assessment: Incomplete evidence
Weighted evidence coverage: 100.0%
Page diagnostics: 0 failed, 1 unknown
Pages sampled: 2
Snapshot score: 100/100 (legacy structural score)
```

The setup page has zero discoverable same-origin navigation links in its saved HTML. The report flags that gap as unknown even though every weighted structural check passes. The fixture is synthetic, and the snapshot audit makes no HTTP or DNS requests. [Demo walkthrough](examples/README.md)

## What it checks

| Audit area | Evidence |
| --- | --- |
| Crawler access | Robots policy for a chosen user agent, including the selected group and matching rule |
| Static website content | Titles, headings, landmarks, readable text, and signs that content may depend on JavaScript |
| Links and forms | Discoverable internal links, static label signals such as image alt text, and visible form controls |
| Structured data and discovery | Sitemap structure, typed JSON-LD, and bounded same-origin page sampling |
| OpenAPI contracts | JSON operation inventory, responses, path parameters, security declarations, and local JSON Pointer references |

Live scans sample one page by default. Use `--max-pages 3` for a small same-origin sample and `--crawler ExampleBot` to check that crawler's robots policy. Additional page fetches use the toolkit's own robots policy. [Scoring and evidence coverage](docs/methodology.md) · [Supported checks and limits](docs/release-notes-v0.2.0.md)

## Compare results and add CI gates

Save JSON reports before and after a change, then compare them offline:

```sh
agent-readiness scan https://example.com --output json > before.json
# Deploy your changes before taking the second sample.
agent-readiness scan https://example.com --output json > after.json
agent-readiness compare before.json after.json --output markdown
```

The comparison shows status changes by check and page. Numeric deltas in terminal and Markdown output require aligned evidence. JSON consumers can use `comparable_delta`.

Use `--require sitemap` to gate on a specific passing check, or `--min-score 80` to gate on the legacy structural score with complete weighted evidence. A failed gate exits with code 1. Invalid input exits with code 2. [Benchmarks and reviewed expectations](docs/benchmarking.md)

## Validation

**158 tests passed** on the release suite. The CI matrix covered Python 3.10–3.13 and passed the package smoke job. [Release CI](https://github.com/MrRex168/agent-readiness-toolkit/actions/runs/48783639787)

**Five-site validation** covered Python.org, React.dev, WeddingFlow, Books to Scrape, and Swagger Petstore. The independent review used captured HTML and the Petstore OpenAPI contract. Offline replay verified all 10 source fingerprints and confirmed the fix for false warnings on 22 image-only links with valid alt text. The sample covers static entry pages and one API contract. [Evidence collection](https://github.com/MrRex168/agent-readiness-toolkit/actions/runs/48775109632) · [Offline replay](https://github.com/MrRex168/agent-readiness-toolkit/actions/runs/48776326149)

## Offline evidence and safety

For your own offline audit, supply `manifest.json` with the original HTTPS URL and an `index.html` file. Include robots, sitemap, or OpenAPI files as available. Snapshots support SHA-256 verification and report fingerprints for the saved files. [Snapshot fixtures](examples/README.md) · [Evidence collection and review](docs/github-hosted-validation.md)

Run live scans in a trusted local environment. The CLI pins HTTPS connections to screened public addresses, verifies the hostname, and bounds redirects, requests, and response size. It does not execute site scripts, submit forms, or fetch remote OpenAPI references. [Transport and analysis limits](docs/release-notes-v0.2.0.md#compatibility-and-limits)

## Development

From a repository checkout, install the local source and run the test suite:

```sh
python -m pip install -e '.[dev]'
python -m pytest -q
```

Python integrations can call `agent_readiness.core.evaluate()`. [Validation matrix](docs/validation.md) · [Changelog](CHANGELOG.md) · [GitHub release](https://github.com/MrRex168/agent-readiness-toolkit/releases/tag/v0.2.0) · [MIT license](LICENSE)
