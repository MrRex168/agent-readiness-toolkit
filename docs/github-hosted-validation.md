# Collect public-site release validation evidence

Run **Actions → manual-real-world-audit → Run workflow** on `release/v0.2.0`, or use:

```sh
gh workflow run manual-real-world-audit.yml --ref release/v0.2.0
gh run list --workflow manual-real-world-audit.yml --branch release/v0.2.0
gh run download RUN_ID -n real-world-audit-evidence -D audit-evidence
```

The fixed cohort includes Python.org (server-rendered), React documentation
(JavaScript framework docs), WeddingFlow (SaaS), Books to Scrape (e-commerce
sandbox), and Swagger Petstore (API documentation and OpenAPI sandbox). The
collector makes GET requests for one entry page, root robots and sitemap
resources, and the explicitly listed Petstore JSON specification. It uses
pinned HTTPS, at most ten requests per target including same-origin redirects,
and no authentication or interaction. A framework documentation site can
provide substantive static HTML. Record script dependence as verified only
where the collected entry evidence supports that observation.

## Review the evidence

1. Read `summary.json` and each `collection.json` for sampled URLs, HTTP
   outcomes, timestamps, and response and saved-file fingerprints. Source element counts and OpenAPI path counts are extracted before scanner evaluation. These facts support review and do not establish check-level correctness.
2. Inspect saved HTML, robots, sitemap and OpenAPI resources before reading
   `report.json` or `report.md`. Record the observed content, access rules,
   navigation, controls, and contract operations in `review.json`.
3. Compare that review to the generated report. Record false passes, false
   failures, unknown checks, a source location for each disagreement, and a
   proposed remedy. Include reviewer and date.
4. Replay with `agent-readiness snapshot FOLDER`. Add `--profile api` for
   Petstore. Use `agent-readiness benchmark FOLDER/report.json FOLDER/review.json`
   after completing the legacy check expectations.

A blocked entry produces collection metadata without an audit score. Optional
404 and 410 responses establish absence. Other errors remain unknown. Raw
response hashes refer to the acquired bytes and snapshot hashes refer to files
normalized as UTF-8. Run annotations expose retrieval outcomes and aggregate
report metadata for environments that cannot reach GitHub's artifact storage.

Download the artifact before its seven-day expiration. It contains third-party
content. Keep the files private unless redistribution is permitted.
