"""Static page observations and bounded, same-origin URL discovery."""
from collections import deque
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup

from .report import diagnostic_identity
from .robots import robots_access, robots_evidence
from .transport import USER_AGENT, safe_url


def origin(url):
    parsed = urlsplit(url)
    return parsed.scheme, (parsed.hostname or "").lower(), parsed.port or 443


def page_url(base, link, seed):
    try:
        if not link or any(ord(char) <= 32 for char in link) or "\\" in link:
            return None
        parsed = urlsplit(urljoin(base, link))
        if parsed.username is not None or parsed.password is not None or parsed.query:
            return None
        host = parsed.hostname or ""
        authority = f"[{host}]" if ":" in host else host
        url = parsed._replace(fragment="", path=parsed.path or "/", netloc=authority).geturl()
        if origin(parsed.geturl()) == origin(seed) and origin(url) == origin(seed):
            return url
    except ValueError:
        return None
    return None


def excerpt(value, limit=160):
    return " ".join(str(value).split())[:limit]


def diagnostic(key, status, url, evidence, fix="", priority="medium"):
    public_url = safe_url(url)
    return {"id": key, "identity": diagnostic_identity(key, public_url),
            "status": status, "url": public_url, "evidence": evidence,
            "fix": fix, "priority": priority}


def inspect_page(html, url):
    soup = BeautifulSoup(html, "html.parser")
    for element in soup.select("script,style,template,[hidden],[aria-hidden=true]"):
        element.extract()
    main = soup.select_one('main,[role~="main"]')
    text = (main or soup.body or soup).get_text(" ", strip=True)
    links = []
    for anchor in soup.find_all("a", href=True):
        href = page_url(url, anchor["href"], url)
        if href:
            label = anchor.get("aria-label") or anchor.get_text(" ", strip=True)
            links.append((href, excerpt(label)))
    controls = []
    for control in soup.select("form input,form textarea,form select,form button"):
        if control.get("type", "").lower() == "hidden":
            continue
        labelled = control.get("aria-labelledby", "").split()
        label = (control.get("aria-label") or control.find_parent("label")
                 or any(soup.find(id=key) for key in labelled)
                 or (control.get("id") and soup.find("label", attrs={"for": control["id"]})))
        if control.name == "button":
            label = label or control.get_text(" ", strip=True)
        if control.get("type", "").lower() in ("submit", "reset", "button", "image"):
            label = label or control.get("value") or control.get("alt")
            if control.get("type", "").lower() in ("submit", "reset"):
                label = True
        controls.append(bool(label))

    has_content = bool(text) and (main is None or bool(main.get_text(" ", strip=True)))
    findings = [diagnostic(
        "readable_content", "pass" if has_content else "fail", url,
        f"{len(text)} static text characters in {'main landmark' if main else 'page fallback'}"
        + (f". Excerpt: {excerpt(text)}" if text else ""),
        "" if has_content else "Expose meaningful page content in the initial HTML and main landmark.",
        "high",
    )]
    headings = [excerpt(heading.get_text(" ", strip=True)) for heading in soup.find_all("h1")]
    findings.append(diagnostic("page_heading", "pass" if any(headings) else "fail", url,
                               f"Observed H1 headings: {headings[:5]}",
                               "" if any(headings) else "Add a descriptive page heading.", "low"))
    nav_links = len(soup.select("nav a[href], [role=navigation] a[href]"))
    unnamed = sum(not label for _, label in links)
    findings.append(diagnostic("internal_navigation", "fail" if unnamed else "info", url,
                               f"{len(links)} same-origin anchors, {nav_links} navigation anchors, {unnamed} without text labels",
                               "Give each internal link a descriptive label." if unnamed else ""))
    forms = soup.find_all("form")
    if forms or soup.select("button,[role=button]"):
        methods = sorted({form.get("method", "get").lower() for form in forms})[:8]
        unlabeled = controls.count(False)
        findings.append(diagnostic("static_actions", "fail" if unlabeled else "info", url,
                                   f"{len(forms)} forms ({', '.join(methods)}), {len(controls)} controls, {unlabeled} without a static label signal",
                                   "Associate labels with form controls." if unlabeled else ""))
    if len(text) < 100 and BeautifulSoup(html, "html.parser").find("script", src=True):
        findings.append(diagnostic("possible_js_dependency", "info", url,
                                   "Sparse initial HTML and an external script. Rendered content was not evaluated.", priority="low"))
    return findings, links


def sitemap_links(body, url, seed):
    if not isinstance(body, str) or "<!doctype" in body.lower() or "<!entity" in body.lower():
        return []
    try:
        root = ET.fromstring(body)
    except (ET.ParseError, RecursionError):
        return []
    if root.tag not in ("urlset", "{http://www.sitemaps.org/schemas/sitemap/0.9}urlset"):
        return []
    links = []
    for node in root:
        if node.tag.rsplit("}", 1)[-1] != "url":
            continue
        for child in node:
            if child.tag.rsplit("}", 1)[-1] == "loc" and child.text:
                link = page_url(url, child.text.strip(), seed)
                if link:
                    links.append(link)
                    if len(links) == 100:
                        return links
    return links


def website_diagnostics(url, html, robots, sitemap, fetch_page, *, max_pages, crawler):
    robots_body, robots_reason = robots
    policy_valid = isinstance(robots_body, str) and (not robots_body.strip() or robots_evidence(robots_body)[0])
    missing_policy = robots_body is False and robots_reason in ("HTTP 404", "HTTP 410")
    result, links = inspect_page(html, url)

    def decision(target, token):
        if policy_valid:
            return robots_access(robots_body, token, target)
        return {"allowed": True if missing_policy else None, "group": None, "rule": None}

    def scanner_allows(target):
        return decision(target, USER_AGENT)["allowed"] is True

    def access(target):
        policy = decision(target, crawler)
        allowed = policy["allowed"]
        return diagnostic(
            "crawler_access", "unknown" if allowed is None else "pass" if allowed else "fail", target,
            f"{crawler}: {policy}" if allowed is not None else f"{crawler}: robots policy unavailable or malformed",
            "Review the applicable robots.txt group and rule." if allowed is False else "", "high",
        )

    result.append(access(url))
    pages = [safe_url(url)]
    seen = {page_url(url, url, url)}
    queue = deque()
    scheduled = set(seen)

    def enqueue(entries, depth):
        for candidate in entries:
            if len(scheduled) >= 150:
                break
            if candidate not in scheduled:
                scheduled.add(candidate)
                queue.append((candidate, depth))

    enqueue((link for link, _ in links), 1)
    enqueue(sitemap_links(sitemap, url, url), 1)
    attempts = 0
    while max_pages > 1 and queue and attempts < max_pages - 1:
        candidate, depth = queue.popleft()
        attempts += 1
        result.append(access(candidate))
        if not scanner_allows(candidate):
            result.append(diagnostic("page_acquisition", "unknown", candidate, "Skipped by scanner robots policy"))
            continue
        body, reason, final = fetch_page(candidate, scanner_allows)
        if body is None:
            result.append(diagnostic("page_acquisition", "unknown", candidate, reason))
            continue
        if safe_url(final) in pages:
            continue
        findings, new_links = inspect_page(body, final)
        result.extend(findings)
        pages.append(safe_url(final))
        if depth < 2 and len(scheduled) < 150:
            enqueue((link for link, _ in new_links), depth + 1)
    return result, pages
