# Agent Readiness Toolkit

**Audit your website or API's machine-readability. Get a score, evidence, and actionable fixes.**

Free, open-source Python CLI for developers, API teams and technical SEO practitioners. Check observable signals that automated systems can use to interpret websites and APIs, compare changes and add quality gates to CI. **No API key or LLM required.**

[![Release](https://img.shields.io/github/v/release/MrRex168/agent-readiness-toolkit)](https://github.com/MrRex168/agent-readiness-toolkit/releases/latest) [![CI](https://github.com/MrRex168/agent-readiness-toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/MrRex168/agent-readiness-toolkit/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**In 30 seconds:** scan a public HTTPS website → inspect failed checks and supporting evidence → fix issues → compare before/after results. Scores are technical signals, not proof of AI-agent compatibility.

## Quick start

Requires Python 3.10+.

```bash
python -m pip install "git+https://github.com/MrRex168/agent-readiness-toolkit.git@v0.1.0"
agent-readiness scan https://example.com
agent-readiness scan https://example.com --output json
agent-readiness scan https://example.com --output markdown
agent-readiness scan https://api.example.com --profile api --api-url https://api.example.com/openapi.json
```

## Try the 30-second offline demo

Clone the repository and install it as shown in [Development](#development), then run:

```bash
agent-readiness snapshot examples/demo-site --output terminal
agent-readiness snapshot examples/demo-before --output json > before.json
agent-readiness snapshot examples/demo-site --output json > after.json
agent-readiness compare before.json after.json
```

This demo uses **synthetic evidence**, requires no website requests, and illustrates individual findings plus before/after changes. See [the demo walkthrough](examples/README.md).

## What v0.2 checks

- Static content, headings, internal links, navigation, and form label signals.
- Crawler-specific robots decisions with the selected group and matched rule.
- Same-origin link and sitemap URL sampling, limited to one page by default.
- OpenAPI JSON operation inventory, responses, path parameters, security
  declarations and local JSON Pointer references.
- Evidence coverage, prioritized diagnostics, and report schema and methodology versions.

```sh
agent-readiness scan https://example.com --max-pages 3 --crawler ExampleBot --output markdown
agent-readiness snapshot examples/demo-site --max-pages 2 --output markdown
```

`--crawler` selects the policy to analyze. Additional page fetches use the
toolkit's own robots policy and remain read-only. The JSON `score` field is the
legacy weighted structural score. Inspect `assessment`, `coverage`, and
`diagnostics` alongside it. See [methodology](docs/methodology.md).

## Security limitations

The default live path pins connections to a screened public address while
verifying TLS for the requested hostname. It uses same-origin HTTPS redirects,
bounded requests, an identity-encoded response limit, and a throttle pause
between request starts. It stops scheduling requests on HTTP 429 or 503.
Use the CLI in a trusted local environment. The project does not provide an
arbitrary-URL hosted service.

External HTML is parsed as data. Scripts are never run, forms are never
submitted, and external OpenAPI references are never fetched. See the
[release notes](docs/release-notes-v0.2.0.md) for transport and analysis limits.

## Development

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
```

## Scope

The checks validate surface signals, not comprehensive Schema.org semantic correctness or full OpenAPI conformance. The CLI also supports before/after comparisons, benchmark agreement gates, CI scan gates and offline evidence snapshots. The release notes document remaining limits and the real-world validation plan.

MIT licensed. See [methodology](docs/methodology.md).

## Compare before and after

Save JSON reports, make your website changes, then compare:

```bash
agent-readiness scan https://example.com --output json > before.json
# Deploy your changes
agent-readiness scan https://example.com --output json > after.json
agent-readiness compare before.json after.json
agent-readiness compare before.json after.json --output markdown
```

Current reports include `comparable_delta`, which is null when scope or coverage changes. The legacy `delta` remains available. Comparison labels failed-to-passed checks as **fixed**, passed-to-failed checks as **regressed**, and changes involving unknown or missing checks as **changed**. The comparison is offline and requires matching target URLs and profiles. A score delta is not a substitute for reviewing the check-level evidence.

## Audit accuracy

Sitemap checks parse XML and recognize both `urlset` and `sitemapindex` roots, including the standard sitemap namespace. JSON-LD checks require a context and at least one typed entity, including entities nested in an `@graph`. This is **not** a full Schema.org validation: it checks structural evidence, not whether claims are accurate or complete.

## Reproducible validation

The [validation matrix](docs/validation.md) documents deterministic website and API scenarios, expected results, and current accuracy limitations. Run `python -m pytest -q` to verify behavior without accessing external websites.

## Python integration

Use `agent_readiness.core.evaluate(url, profile="website")` as the canonical Python entrypoint. The older `agent_readiness.cli.audit(...)` function remains as a compatibility alias and delegates to the same engine. The CLI `scan` command also uses `evaluate`.

## Benchmark audit accuracy

Compare a saved JSON report against manually reviewed expected check statuses:

```bash
agent-readiness review-template report.json > reference.json
# Independently review evidence and fill in expected statuses in reference.json
agent-readiness benchmark report.json reference.json
agent-readiness benchmark report.json reference.json --output json
```

See [benchmarking methodology](docs/benchmarking.md). This measures agreement with human-reviewed expectations; the [limited three-site review](docs/validation-results-v0.1.0.md) is not a representative accuracy benchmark.

## CI benchmark gate

Use a reviewed reference file to fail CI when check-level agreement falls below a chosen threshold:

```bash
agent-readiness benchmark report.json reference.json --min-accuracy 95
```

Exit code `0` means the gate passed, `1` means agreement fell below the threshold, and `2` means invalid input. Without `--min-accuracy`, the command reports mismatches without failing the build. The gate measures agreement with **your reviewed expectations**, not actual agent performance.

## CI scan gates

Optionally fail a pipeline when a scan score is too low or a required check does not pass:

```bash
agent-readiness scan https://example.com --min-score 80
agent-readiness scan https://example.com --require sitemap --require jsonld
agent-readiness scan https://example.com --output json --min-score 80 > report.json
```

Exit code `0` means all configured gates pass, `1` means a gate fails, and `2` means an invalid scan or input. Without gate options, scans remain reporting-only. Required checks with `unknown` or missing status do **not** pass. Minimum-score gates require full legacy evidence coverage. Use named checks for narrower CI rules.

## Offline snapshot audits

Audit previously collected website evidence **without making any HTTP or DNS requests**. Create a directory containing `manifest.json` and `index.html`; optionally include `robots.txt`, `sitemap.xml`, and `openapi.json` for API audits.

```json
{"url":"https://example.com"}
```

```bash
agent-readiness snapshot ./evidence --output json > report.json
agent-readiness snapshot ./evidence --profile api
```

For an API snapshot, include `"api_url":"https://example.com/openapi.json"` in the manifest and supply `openapi.json`. Missing optional files are **unknown** unless the manifest records a confirmed HTTP 4xx/5xx failure in an `http_status` mapping, such as `"http_status":{"sitemap.xml":404}`. Confirmed Recorded snapshot HTTP failures retain the v0.1 **fail** interpretation. In the v0.2 live transport, only HTTP 404 and 410 are treated as verified resource absence. Snapshot files must be at most 1 MB each. The snapshot command is intended for reproducible review of **locally obtained evidence**; it does not download websites or prove that the saved evidence is current.

## Verify snapshot evidence integrity

For reproducible reviews, optionally add SHA-256 digests of saved files to `manifest.json`:

```json
{
  "url": "https://example.com",
  "sha256": {
    "index.html": "REPLACE_WITH_64_CHARACTER_SHA256_HEX_DIGEST"
  }
}
```

The snapshot command rejects checksum mismatches, invalid digests, checksums for missing files, and symbolic links. Every successful snapshot report includes `evidence_sha256` fingerprints, even if the manifest omits checksums. Hashes demonstrate file consistency, **not** that the files originated from the stated website or reflect its current state.

## Release status

**v0.2.0 is a release candidate.** The install command above uses the published v0.1.0 tag. Install the candidate from its checkout with `python -m pip install -e .`. **v0.1.0 is released.** [Download the release](https://github.com/MrRex168/agent-readiness-toolkit/releases/tag/v0.1.0), review the [changelog](CHANGELOG.md), [validation record](docs/validation-results-v0.1.0.md), and [validation protocol](docs/real-world-validation.md). Passing CI alone does not establish real-world audit accuracy.

## OpenAPI evidence checks

For the API profile, the scanner checks that a JSON document declares an OpenAPI 3.x or Swagger 2.0 version, includes non-empty `info.title` and `info.version`, and contains structurally valid `paths` and operation objects. Failed checks now include a specific reason. **This is not full OpenAPI conformance validation**: schemas, references, parameter definitions and responses are not comprehensively checked. YAML specifications are not supported in this version.

## Validate without a local Python environment

Maintainers can manually run the [GitHub-hosted public-site audit](docs/github-hosted-validation.md) to collect candidate reports and blank independent review worksheets. This is an opt-in workflow for three fixed public targets, not a representative accuracy benchmark. Review captured evidence independently before drawing conclusions.

## Limited real-world validation

The [v0.1.0 validation record](docs/validation-results-v0.1.0.md) documents 21 check outcomes across three public websites, the identified corrections and source integrity hashes. This is a small manual evidence review, **not** a representative accuracy estimate or proof of agent compatibility.
