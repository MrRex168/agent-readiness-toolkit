"""Read-only audit checks and evidence-based scoring."""
from __future__ import annotations
import json
from typing import Callable
from urllib.parse import urljoin, urlsplit
import httpx
from bs4 import BeautifulSoup
from .validators import sitemap_valid, jsonld_types
from .transport import Fetcher, public_https, safe_url
from .website import diagnostic, page_url, website_diagnostics
from .report import report_metadata
from .robots import robots_evidence
from .openapi import contract_diagnostics, openapi_evidence

def evaluate(url: str, profile: str = "website", api_url: str | None = None, client: httpx.Client | None = None, *, fetch: Callable[[str], tuple[str | bool | None, str]] | None = None, max_pages: int = 1, crawler: str = "AgentReadinessToolkit") -> dict:
    from .cli import guard, get
    if profile not in {"website", "api"}:
        raise ValueError("profile must be website or api")
    if not 1 <= max_pages <= 10 or not crawler or any(not (char.isascii() and (char.isalpha() or char in "_-")) for char in crawler):
        raise ValueError("Use 1–10 pages and a valid robots product token")
    transport = None
    if fetch is None:
        if client is None:
            public_https(url)
            transport = Fetcher()
            fetch = lambda target: transport.fetch(target).legacy()
        else:
            guard(url)
            fetch = lambda target: get(client, target)
    if api_url and urlsplit(api_url).hostname != urlsplit(url).hostname:
        raise ValueError("API URL must share the website hostname")
    findings = []
    def check(key, value, weight, evidence, fix):
        findings.append({"id":key, "status":"unknown" if value is None else "pass" if value else "fail",
                         "weight":weight, "evidence":evidence, "fix":"" if value else fix})
    html, detail = fetch(url)
    if not isinstance(html, str):
        raise ValueError("Root HTML unavailable: " + detail)
    if transport is not None and transport.observations[url].content_type not in (None, "text/html", "application/xhtml+xml"):
        raise ValueError("Root response is not HTML")
    soup = BeautifulSoup(html, "html.parser")
    check("title", bool(soup.title and soup.title.get_text(strip=True)), 10, safe_url(url), "Add descriptive title")
    desc = soup.find("meta", attrs={"name":"description"})
    check("description", bool(desc and desc.get("content", "").strip()), 10, safe_url(url), "Add accurate meta description")
    check("language", bool(soup.html and soup.html.get("lang")), 5, safe_url(url), "Set html lang")
    check("main", soup.find("main") is not None or soup.find(attrs={"role": lambda value: isinstance(value, str) and "main" in value.lower().split()}) is not None, 10, safe_url(url), "Add main landmark")
    auxiliary = {}
    for path, weight, key in [("/robots.txt",10,"robots"),("/sitemap.xml",10,"sitemap")]:
        target = urljoin(url,path)
        body, status = fetch(target)
        auxiliary[key] = (body, status)
        if body is None:
            value, evidence = None, status
        elif body is False:
            value, evidence = False, status
        elif key == "robots":
            value, evidence = robots_evidence(body)
        else:
            value = sitemap_valid(body)
            evidence = "Recognized sitemap XML root" if value else "Invalid sitemap XML"
        fix = f"Inspect the retrieval result and rerun when {path} is accessible." if value is None else "Publish a valid " + path
        check(key, value, weight, safe_url(target) + ": " + evidence, fix)
    valid, types = jsonld_types([s.string or s.get_text() for s in soup.find_all("script", attrs={"type":"application/ld+json"})])
    check("jsonld",valid,20,safe_url(url)+": "+str(types),"Add accurate JSON-LD describing the business")
    contract = None
    contract_missing = False
    if profile == "api":
        if not api_url:
            for link in soup.find_all("link", href=True):
                href = link["href"]
                if "openapi" in href.lower() and (candidate := page_url(url, href, url)):
                    api_url = candidate
                    break
        if not api_url:
            check("openapi",None,25,"No advertised specification","Provide --api-url to validate an API")
        else:
            body,status = fetch(api_url)
            contract_missing = body is False
            if body is None:
                check("openapi",None,25,safe_url(api_url)+": "+status,"Make the document accessible")
            else:
                if isinstance(body, str):
                    contract = contract_diagnostics(body)
                ok, evidence = openapi_evidence(body) if isinstance(body,str) else (False,status)
                check("openapi",ok,25,safe_url(api_url)+": "+evidence,"Publish a structurally valid OpenAPI JSON document")
    denominator=sum(x["weight"] for x in findings if x["status"]!="unknown")
    numerator=sum(x["weight"] for x in findings if x["status"]=="pass")
    def fetch_page(target, allow):
        if transport is not None:
            observation = transport.fetch(target, allow=allow)
            if observation.content_type not in (None, "text/html", "application/xhtml+xml"):
                return None, "Response is not HTML", observation.final_url
            return observation.text, observation.reason, observation.final_url
        body, reason = fetch(target)
        return body if isinstance(body, str) else None, reason, target

    entry = transport.observations[url].final_url if transport is not None else url
    diagnostics, pages = website_diagnostics(
        entry, html, auxiliary["robots"], auxiliary["sitemap"][0], fetch_page,
        max_pages=max_pages, crawler=crawler,
    )
    if profile == "api":
        status = ("fail" if contract_missing else "unknown") if contract is None else (
            "fail" if not contract["valid_structure"] or contract.get("issue_counts") else "pass"
        )
        diagnostics.append(diagnostic(
            "api_contract", status, api_url or url,
            ("The requested contract was not found" if contract_missing else "Contract evidence unavailable") if contract is None else (
                f"{contract['operations']} operations, {contract.get('issue_counts', {})}. {contract['detail']}"
            ),
            "" if status == "pass" else (
                "Check the spec URL and rerun once a public JSON response is available." if status == "unknown"
                else "Publish the contract at the declared URL and address the listed operation or reference issues."
            ),
            "high",
        ))
    priorities = {"high": 0, "medium": 1, "low": 2}
    diagnostics.sort(key=lambda item: (item["status"] not in ("fail", "unknown"), priorities[item["priority"]]))
    summary = report_metadata(findings)
    summary["diagnostic_counts"] = {status: sum(item["status"] == status for item in diagnostics)
                                    for status in ("pass", "fail", "unknown", "info")}
    summary["assessment"] = (
        "issues_observed" if any(item["status"] == "fail" for item in diagnostics + findings)
        else "incomplete" if summary["diagnostic_counts"]["unknown"] or summary["confidence"] == "partial"
        else "observed_checks_pass"
    )
    if contract is not None:
        summary["api_contract"] = contract
    acquisition = {"source": "live", "resources": [item.metadata() for item in transport.observations.values()]} if transport is not None else {}
    return {**acquisition, "target":safe_url(url),"profile":profile,"score":round(numerator*100/denominator) if denominator else None,
            "score_basis":{"passed_weight":numerator,"applicable_weight":denominator},
            **summary, "diagnostics":diagnostics, "scope":pages,
            "audit_options":{"max_pages":max_pages,"crawler":crawler,"query_redacted":bool(urlsplit(url).query)}, "findings":findings,"disclaimer":"Observable technical signals only; not a guarantee of agent discoverability or preference."}
