# Scoring v0.1

Weights: page title (10), meta description (10), document language (5), semantic main (10), robots.txt (10), sitemap.xml (10), parseable JSON-LD (20), OpenAPI JSON (25, only for API profile).

Score = 100 × sum(passed weights) / sum(passed + failed weights). Unknown observations are excluded. Results expose the raw denominator and check evidence. Missing optional agent protocols are not penalized.

The scanner detects basic structural signals, not comprehensive Schema.org or OpenAPI semantics, AI recommendation ranking, or checkout capability. Security warning: DNS validation is followed by a second HTTP-client resolution; do not expose this version as a hosted arbitrary-URL scanner without connection-level IP pinning.

## v0.2 reports

Schema version 2 and methodology version `0.2` retain v0.1 stable IDs, weights,
and the numeric `score` for compatibility. The score measures observable
structural signals. The headline assessment separately surfaces observed issues
and incomplete evidence, including an unavailable API contract or crawl policy.

`coverage.coverage_percent` divides evaluated weight by applicable legacy
weight. `coverage.observed_quality` divides passed weight by evaluated weight.
Coverage summaries also appear per capability. `confidence` describes
completion of the weighted checks, while `scope` describes the pages actually
inspected. Neither measures correctness of external claims.

`diagnostics` contains unweighted content, access, discovery and contract
observations. An empty landmark or deny-all policy can coexist with a legacy
score of 100. Priority, evidence, affected URL, and remediation explain the
result. There is no cross-site or agent-task success rating. Static affordances
and possible JS dependence are observations only.

Minimum-score gates require the legacy weighted checks to have complete
coverage. The original comparison `delta` is retained. Use
`comparable_delta` for reports with aligned method, source, sampling options,
observed URLs and evaluated check IDs. The synthetic before/after demo changes
coverage and therefore has no comparable delta even though its legacy score
increases. v0.1 reports and benchmark references remain readable.
