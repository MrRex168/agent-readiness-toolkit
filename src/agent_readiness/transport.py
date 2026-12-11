"""Bounded, same-origin HTTPS acquisition for the trusted local CLI."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import http.client
import ipaddress
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit

import httpx


MAX_BYTES = 1_000_000
USER_AGENT = "AgentReadinessToolkit/0.2"
REDIRECTS = {301, 302, 303, 307, 308}


def public_https(url):
    if not isinstance(url, str) or any(ord(char) <= 32 or ord(char) == 127 for char in url) or "\\" in url:
        raise ValueError("Invalid HTTPS URL")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or parsed.password is not None or parsed.port not in (None, 443)):
        raise ValueError("Only public HTTPS hosts on port 443 without credentials are supported")
    normalized = httpx.URL(url).copy_with(fragment=None, port=None)
    host = normalized.raw_host.decode("ascii").rstrip(".").lower()
    if "%" in host or host == "localhost" or host.endswith((".local", ".localhost", ".internal", ".test")):
        raise ValueError("Local or scoped hosts are not supported")
    return normalized


def checked_addresses(host):
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    if not addresses or len(addresses) > 32:
        raise ValueError("Unexpected address count")
    for family, _, _, _, address in addresses:
        ip = ipaddress.ip_address(address[0])
        if (family not in (socket.AF_INET, socket.AF_INET6) or not ip.is_global
                or ip.is_multicast or ip.is_reserved or ip.is_unspecified
                or isinstance(ip, ipaddress.IPv6Address) and (ip.ipv4_mapped or ip.sixtofour or ip.teredo)):
            raise ValueError("Non-public or unsupported IP address blocked")
    return addresses


class PinnedConnection(http.client.HTTPSConnection):
    def __init__(self, host, address, context, timeout):
        super().__init__(host, port=443, context=context, timeout=timeout)
        self.address = address

    def connect(self):
        family, kind, protocol, _, address = self.address
        raw = socket.socket(family, kind, protocol)
        try:
            raw.settimeout(self.timeout)
            raw.connect(address)
            if ipaddress.ip_address(raw.getpeername()[0]) != ipaddress.ip_address(address[0]):
                raise OSError("Connected peer did not match approved address")
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def unavailable_evidence(status, reason=None):
    """Only a confirmed missing resource establishes negative evidence."""
    return (False if status in (404, 410) else None,
            reason or (f"HTTP {status}" if status is not None else "Unavailable"))


@dataclass(frozen=True)
class Observation:
    url: str
    final_url: str
    reason: str
    status: int | None = None
    body: bytes | None = None
    text: str | None = None
    content_type: str | None = None

    def legacy(self):
        if self.text is not None:
            return self.text, "HTTP 200"
        return unavailable_evidence(self.status, self.reason)

    def metadata(self):
        return {
            "url": safe_url(self.url), "final_url": safe_url(self.final_url),
            "reason": self.reason, "status": self.status, "content_type": self.content_type,
            "sha256": hashlib.sha256(self.body).hexdigest() if self.body is not None else None,
        }


def safe_url(url):
    parsed = urlsplit(url)
    return parsed._replace(netloc=parsed.netloc.rsplit("@", 1)[-1], query="", fragment="").geturl()


class Fetcher:
    def __init__(self, *, max_requests=20, max_redirects=3, seconds=30, request_interval=0.25):
        self.remaining = max_requests
        self.max_redirects = max_redirects
        self.deadline = time.monotonic() + seconds
        self.context = ssl.create_default_context()
        self.observations = {}
        self.halted = False
        self.request_interval = request_interval
        self.next_request = 0.0

    def timeout(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Audit deadline reached")
        return min(5, remaining)

    def fetch(self, url, *, allow=None):
        if url not in self.observations:
            self.observations[url] = self._fetch(url, allow)
        return self.observations[url]

    def _fetch(self, url, allow):
        current = url
        status = None
        visited = set()
        try:
            initial = public_https(url)
            current = str(initial)
            for hop in range(self.max_redirects + 1):
                candidate = public_https(current)
                current = str(candidate)
                if candidate.raw_host != initial.raw_host:
                    return Observation(url, current, "Cross-origin redirect blocked")
                if current in visited:
                    return Observation(url, current, "Redirect loop")
                if allow is not None and not allow(current):
                    return Observation(url, current, "Blocked by crawl policy")
                if self.remaining <= 0 or self.halted:
                    return Observation(url, current, "Request budget exhausted or throttled")
                visited.add(current)
                self.timeout()
                addresses = checked_addresses(candidate.raw_host.decode("ascii").rstrip("."))
                wait = self.next_request - time.monotonic()
                if wait > 0:
                    if wait >= self.timeout():
                        raise TimeoutError("Audit deadline reached")
                    time.sleep(wait)
                self.next_request = time.monotonic() + self.request_interval
                self.remaining -= 1
                with self.request(candidate, addresses) as response:
                    status = response.status
                    if status in REDIRECTS:
                        location = response.getheader("Location")
                        if not location or hop == self.max_redirects:
                            return Observation(url, current, "Redirect unavailable or hop limit reached", status)
                        current = urljoin(current, location)
                        continue
                    if status in (429, 503):
                        self.halted = True
                    if status != 200:
                        return Observation(url, current, f"HTTP {status}", status)
                    return self.read_body(url, current, response)
        except (ValueError, httpx.InvalidURL, OSError, http.client.HTTPException) as exc:
            reason = "TLS verification failed" if isinstance(exc, ssl.SSLError) else (
                "Request timed out" if isinstance(exc, TimeoutError) else "Request blocked or unavailable"
            )
            return Observation(url, current, reason, status)
        return Observation(url, current, "Redirect limit reached", status)

    @contextmanager
    def request(self, url, addresses):
        # Alternatives are tried only before sending an HTTP request.
        connection = None
        for address in addresses:
            connection = PinnedConnection(url.raw_host.decode("ascii").rstrip("."), address, self.context, self.timeout())
            try:
                connection.connect()
                break
            except ssl.SSLError:
                raise
            except OSError:
                connection.close()
        else:
            raise OSError("No approved destination was reachable")
        try:
            connection.request("GET", url.raw_path.decode("ascii"), headers={
                "User-Agent": USER_AGENT, "Accept-Encoding": "identity", "Connection": "close",
            })
            with connection.getresponse() as response:
                yield response
        finally:
            connection.close()

    def read_body(self, url, current, response):
        content_type = response.headers.get_content_type() if response.getheader("Content-Type") else None
        if response.getheader("Content-Encoding", "identity").lower().strip() != "identity":
            return Observation(url, current, "Unsupported response encoding", 200, content_type=content_type)
        length = response.getheader("Content-Length")
        if length is not None and (not length.isdecimal() or int(length) > MAX_BYTES):
            return Observation(url, current, "Response too large or invalid length", 200, content_type=content_type)
        data = bytearray()
        while len(data) <= MAX_BYTES:
            self.timeout()
            chunk = response.read1(min(65536, MAX_BYTES + 1 - len(data)))
            if not chunk:
                if response.length not in (None, 0):
                    return Observation(url, current, "Incomplete response", 200, content_type=content_type)
                raw = bytes(data)
                encoding = response.headers.get_content_charset() or "utf-8"
                try:
                    text = raw.decode(encoding, errors="replace")
                except (LookupError, UnicodeError):
                    text = raw.decode("utf-8", errors="replace")
                return Observation(url, current, "ok", 200, raw, text, content_type)
            data.extend(chunk)
        return Observation(url, current, "Response too large", 200, content_type=content_type)
