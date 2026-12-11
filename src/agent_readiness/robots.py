"""Conservative robots.txt syntax checks; not a crawler permission engine."""
from __future__ import annotations

def robots_evidence(body: str) -> tuple[bool, str]:
    """Validate that robots.txt has at least one user-agent group.

    This checks basic syntax, not whether a particular bot may crawl a URL.
    """
    if not body.strip():
        return False, "Empty robots.txt"
    agents = 0
    rules = 0
    seen_agent = False
    for raw in body.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" not in line:
            return False, f"Malformed directive: {line[:80]}"
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if not value:
                return False, "Empty User-agent directive"
            agents += 1
            seen_agent = True
        elif key in {"allow", "disallow"}:
            if not seen_agent:
                return False, f"{key} directive before any User-agent"
            rules += 1
        elif key in {"sitemap", "host", "crawl-delay", "clean-param", "request-rate"}:
            pass  # Common extensions and sitemap metadata.
        else:
            # Unknown extension directives are allowed by the protocol.
            pass
    if not agents:
        return False, "No User-agent group found"
    return True, f"{agents} User-agent directive(s), {rules} allow/disallow rule(s)"


def robots_groups(body):
    """Parse consecutive user-agent lines and the rules attached to them."""
    groups = []
    agents, rules = [], []
    has_rules = False
    for line in body.splitlines():
        key, separator, value = line.split("#", 1)[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if not separator or not value and key == "user-agent":
            continue
        if key == "user-agent":
            if has_rules:
                groups.append((agents, rules))
                agents, rules = [], []
                has_rules = False
            agents.append(value.lower())
        elif key in ("allow", "disallow") and agents:
            has_rules = True
            if value.startswith("/"):
                rules.append((key, value))
    if agents:
        groups.append((agents, rules))
    return groups


def robots_access(body, user_agent, url):
    """Evaluate product-token groups and the most specific matching path rule."""
    import re
    from urllib.parse import quote, urlsplit

    def normalize(value):
        value = quote(value, safe="/?%=&:;@!$'()+,*[]~-._")
        return re.sub(r"%([0-9a-fA-F]{2})", lambda match: decode_octet(match[1]), value)

    def decode_octet(value):
        char = chr(int(value, 16))
        return char if char in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~" else "%" + value.upper()

    groups = robots_groups(body)
    token = user_agent.split("/", 1)[0].lower()
    selected = [rules for agents, rules in groups if token in agents]
    group = token if selected else "*"
    if not selected:
        selected = [rules for agents, rules in groups if "*" in agents]
    parsed = urlsplit(url)
    path = normalize((parsed.path or "/") + ("?" + parsed.query if parsed.query else ""))
    matches = []
    for rules in selected:
        for directive, rule in rules:
            # Ordered literal matching avoids regex backtracking on wildcard rules.
            terminal = rule.endswith("$")
            pattern = normalize(rule[:-1] if terminal else rule)
            first, *parts = pattern.split("*")
            if not path.startswith(first):
                continue
            remaining = path[len(first):]
            if terminal and parts:
                last = parts.pop()
                if not remaining.endswith(last):
                    continue
                remaining = remaining[:len(remaining) - len(last)]
            for part in parts:
                index = remaining.find(part)
                if index == -1:
                    break
                remaining = remaining[index + len(part):]
            else:
                if not terminal or "*" in pattern or not remaining:
                    matches.append((len(pattern.replace("*", "")), directive == "allow", rule))
    if not matches:
        return {"allowed": True, "group": group if selected else None, "rule": None}
    _, allowed, rule = max(matches)
    return {"allowed": allowed, "group": group, "rule": rule[:200]}
