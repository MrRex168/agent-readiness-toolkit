from contextlib import contextmanager
from email.message import Message
from unittest.mock import Mock, patch
import ipaddress
import socket

import pytest

from agent_readiness.transport import Fetcher, MAX_BYTES, PinnedConnection, checked_addresses


PUBLIC = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))


def test_connection_uses_numeric_peer_and_origin_tls_name():
    with patch("agent_readiness.transport.socket.socket") as make_socket:
        raw = make_socket.return_value
        raw.getpeername.return_value = PUBLIC[-1]
        context = Mock()
        connection = PinnedConnection("example.com", PUBLIC, context, 2)
        connection.connect()
        raw.connect.assert_called_once_with(PUBLIC[-1])
        context.wrap_socket.assert_called_once_with(raw, server_hostname="example.com")


@pytest.mark.parametrize("host", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "224.0.0.1", "::ffff:127.0.0.1"])
def test_rejects_mixed_nonpublic_answers(host):
    family = socket.AF_INET if ipaddress.ip_address(host).version == 4 else socket.AF_INET6
    with patch("agent_readiness.transport.socket.getaddrinfo", return_value=[
        PUBLIC, (family, socket.SOCK_STREAM, 6, "", (host, 443)),
    ]), pytest.raises(ValueError):
        checked_addresses("example.com")


def response(status=200, headers=(), chunks=(b"body", b"")):
    result = Mock(status=status, length=None)
    result.headers = Message()
    for key, value in headers:
        result.headers[key] = value
    result.getheader.side_effect = result.headers.get
    result.read1.side_effect = chunks
    return result


@pytest.fixture
def acquisition(monkeypatch):
    monkeypatch.setattr("agent_readiness.transport.checked_addresses", lambda host: [PUBLIC])
    fetcher = Fetcher(max_requests=2)
    replies = {}
    visited = []

    @contextmanager
    def request(url, addresses):
        visited.append(str(url))
        yield replies[str(url)]

    monkeypatch.setattr(fetcher, "request", request)
    return fetcher, replies, visited


def test_same_origin_redirect_counts_against_budget(acquisition):
    fetcher, replies, visited = acquisition
    replies["https://example.com/"] = response(302, [("Location", "/guide")])
    replies["https://example.com/guide"] = response()
    assert fetcher.fetch("https://example.com/").text == "body"
    assert fetcher.fetch("https://example.com/other").text is None
    assert visited == ["https://example.com/", "https://example.com/guide"]


@pytest.mark.parametrize("location", ["https://other.example/guide", "http://example.com/guide", "/hidden"])
def test_redirect_rechecks_destination_scope_and_crawl_policy(acquisition, location):
    fetcher, replies, visited = acquisition
    replies["https://example.com/"] = response(302, [("Location", location)])
    assert fetcher.fetch("https://example.com/", allow=lambda url: not url.endswith("/hidden")).text is None
    assert visited == ["https://example.com/"]


def test_response_limit_and_throttling(acquisition):
    fetcher, replies, visited = acquisition
    replies["https://example.com/"] = response(chunks=(b"x" * MAX_BYTES, b"x"))
    assert fetcher.fetch("https://example.com/").reason == "Response too large"
    replies["https://example.com/slow"] = response(429)
    assert fetcher.fetch("https://example.com/slow").status == 429
    assert fetcher.fetch("https://example.com/after").text is None
    assert len(visited) == 2
