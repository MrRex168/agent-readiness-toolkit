# Agent Readiness Toolkit v0.2.0 release candidate

The CLI reports static website and API diagnostics with evidence, scope,
coverage and prioritized fixes. The core is deterministic and offline snapshots
do not require network access. The trusted local live client uses pinned
public-address HTTPS with hostname verification and bounded redirects.

## Technical decisions and research

- [Lighthouse](https://github.com/GoogleChrome/lighthouse) audits page quality in a browser workflow. Its broader page audit illustrates why static evidence needs a visible scope. This toolkit keeps the core independent of rendering.
- [axe-core](https://github.com/dequelabs/axe-core) is a web accessibility testing engine. Static form-label and navigation signals here support triage. Accessibility-tree and interaction checks belong in dedicated testing.
- [Spectral](https://github.com/stoplightio/spectral) offers ruleset-based JSON and YAML linting, including OpenAPI. The toolkit focuses on operation discoverability and contract evidence, leaving comprehensive linting to dedicated tools.
- The [OpenAPI 3.1.1 source](https://github.com/OAI/OpenAPI-Specification/blob/main/versions/3.1.1.md) grounds operation, parameter, response and security checks. JSON contract analysis does not invoke operations or resolve remote references.
- [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html) is the robots policy reference. The implementation covers product-token groups, wildcard patterns, most-specific matching and allow ties. This is not a crawler vendor compatibility guarantee. The RFC Editor host was unavailable through the Cloud proxy during this upgrade. Direct agent-readiness competitor coverage could not be verified from the sources available.

## Compatibility and limits

Legacy check IDs, JSON score and delta fields, report readers, and the primary CLI commands remain available. Page comparisons include diagnostic transitions. Human-readable reports lead with findings and reserve score deltas for aligned evidence. HTTP 404 and 410 establish missing optional resources in both live scans and replay. Other HTTP errors remain unknown. Partial evidence now fails a minimum-score gate. Default live fetching no
longer uses the compatibility HTTPX path for injected clients. Injected clients
and fetch callbacks remain trusted Python integration boundaries.

The default page sample is one. Sampling up to ten uses same-origin plain links
and the root sitemap URL set, obeys the scanner's robots policy for additional
pages, and has a separate 20-request budget including redirects. Sitemap index
recursion, advertised alternate sitemaps and cross-origin redirects are outside
this release. Redirects from the explicit starting page are bounded and
same-origin. The transport asks for identity encoding and skips compressed
responses. Its wall-clock budget is checked between operations, with socket
timeouts. System DNS and in-flight headers can exceed the elapsed-time budget.
Keep hosted execution out of scope.

Snapshot bundles accept an optional `pages` mapping with up to nine fixed
`page-1.html` through `page-9.html` names. The maintainer collector saves normalized
UTF-8 evidence. Snapshot fingerprints describe the saved bytes. Live metadata
hashes identity-encoded response bytes. Neither establishes provenance on its own.

## Release validation

Run the supported Python CI matrix, install both distribution artifacts in
fresh environments, and exercise the offline demo from the installed command.
Review transport policy tests, then independently review evidence from a small
authorized set of server-rendered, JS-heavy, SaaS, e-commerce and API sites.
Record sampled URLs, agent token, collection time, artifact hashes, disagreements
and coverage. Use the same methodology and scope for paired remediation samples.
The fixtures and three-site v0.1 record do not establish live v0.2 accuracy.

The [hosted validation guide](github-hosted-validation.md) describes the fixed cohort and artifact review. Review raw captured evidence before opening scanner output, then record disagreements, unknowns and acquisition limitations. Record the review and any resulting corrections before publication.

### Final static navigation correction

The independent review of artifact `16518251113` identified three
`internal_navigation` false failures across 22 image-only links with non-empty
alternative text. The check now recognizes linked-image alt text, explicit
ARIA names and referenced labels, link text, and title fallback. A page with
zero eligible static links has an explicit discovery gap. Browser-rendered
navigation is outside this observation. The check reports the presence of a
static name signal, so a label can still warrant a usability review.

To verify the correction on the same bytes, dispatch the validation workflow
with `replay_run_id=48775109632`. Replay checks saved fingerprints before
comparing diagnostic results and makes no requests to the sampled sites.
