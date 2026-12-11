# Reproducible demo

All evidence here is **synthetic**. No real website was scanned and no external network access is needed.

Run from the repository root after installing the package:

```bash
agent-readiness snapshot examples/demo-before --output json > before.json
agent-readiness snapshot examples/demo-site --output json > after.json
agent-readiness compare before.json after.json
```

The before snapshot intentionally omits the page language, meta description, main landmark, structured data, robots.txt and sitemap.xml. Missing optional files are **unknown**, not failures. The complete after snapshot supplies those files.

Use `agent-readiness snapshot examples/demo-site --output terminal` to see individual check evidence.

A higher score does **not** prove an AI agent will prefer the site. This demo exercises deterministic signal checks and comparison behavior.

## Sample two pages offline

```sh
agent-readiness snapshot examples/demo-site --max-pages 2 --output markdown
```

The manifest maps the linked `/setup` route to `page-1.html`. The report
includes observations for both pages. No network is needed.

## Replay your own evidence

Put `index.html` and `manifest.json` in the same directory. Declare the
original HTTPS URL in the manifest:

```json
{"url":"https://example.com"}
```

Add `robots.txt` or `sitemap.xml` if available. For an API snapshot, include
`openapi.json` and set `api_url` in the manifest to its original same-host
HTTPS URL. Run the matching profile:

```sh
agent-readiness snapshot ./evidence --output json > report.json
agent-readiness snapshot ./api-evidence --profile api --output json
```

Record observed HTTP outcomes for optional resources in `http_status`, for
example `{"sitemap.xml":404}`. HTTP 404 and 410 establish absence. Other HTTP
errors and uncollected resources remain unknown. Each snapshot file must be
at most 1 MB. You can add expected SHA-256 digests under `sha256` by filename.
The report includes `evidence_sha256` for the saved bytes.
