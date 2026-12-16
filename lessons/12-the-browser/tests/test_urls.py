"""URL checks: which schemes may be opened, the allowlist, and browser_open permission rules."""
import pytest

from agent.permissions import Decision, PermissionPolicy
from agent.tools.registry import Tool
from agent.urls import check_url, normalize_url, url_allowed


@pytest.mark.parametrize("url", ["file:///etc/passwd", "javascript:alert(1)",
                                 "data:text/html,<p>x</p>", "chrome://settings",
                                 "ftp://example.com/x"])
def test_check_url_refuses_other_schemes(url):
    error = check_url(url)
    assert error is not None and error.startswith("Error: only http and https URLs")


@pytest.mark.parametrize("url", ["http://127.0.0.1:1/", "https://example.com/a?b=c",
                                 "example.com/x"])
def test_check_url_accepts_web_urls(url):
    assert check_url(url) is None


def test_check_url_needs_a_host():
    assert check_url("http:///nohost").startswith("Error:")


def test_normalize_adds_https():
    assert normalize_url("example.com/x") == "https://example.com/x"
    assert normalize_url("http://127.0.0.1:5/") == "http://127.0.0.1:5/"


def test_url_allowed_patterns():
    allow = ["http://127.0.0.1:8765/*"]
    assert url_allowed("http://127.0.0.1:8765/a/b?c=1", allow)
    assert not url_allowed("http://127.0.0.1:9999/", allow)
    assert not url_allowed("http://localhost:8765/", allow)
    assert url_allowed("about:blank", allow)
    assert not url_allowed("http://127.0.0.1:8765/", [])


@pytest.mark.parametrize("url, pattern", [
    ("https://evil.example/x.example.com/", "https://*.example.com/*"),
    ("https://evil.example?x.example.com/", "https://*.example.com/*"),
    ("https://evil.example#x.example.com/", "https://*.example.com/*"),
    ("https://evil.example\\x.example.com/", "https://*.example.com/*"),
    ("http://127.0.0.1:8000@evil.example/", "http://127.0.0.1*/*"),
    ("https://evil.example/?x=example.com/", "*example.com/*"),
])
def test_url_allowed_star_in_host_stays_in_host(url, pattern):
    assert not url_allowed(url, [pattern])


def test_url_allowed_wildcards():
    assert url_allowed("https://docs.example.com/a/b?c=d", ["https://*.example.com/*"])
    assert not url_allowed("https://example.com/", ["https://*.example.com/*"])
    assert url_allowed("https://anything.example/a", ["*"])
    assert url_allowed("ws://127.0.0.1:8000/live", ["ws://127.0.0.1:8000/*"])


def test_url_allowed_site_without_final_slash():
    # a browser asks for "/" when the URL has no path
    assert url_allowed("http://127.0.0.1:8765", ["http://127.0.0.1:8765/*"])
    assert url_allowed("http://127.0.0.1:8765?a=b", ["http://127.0.0.1:8765/*"])


def test_browser_open_rule():
    tool = Tool("browser_open", "Open a URL.", {"type": "object", "properties": {
        "url": {"type": "string"}}, "required": ["url"]}, lambda url: "ok")
    policy = PermissionPolicy(allow=["browser_open(http://127.0.0.1:8765/*)"])
    assert policy.check(tool, {"url": "http://127.0.0.1:8765/shop"}) == Decision.ALLOW
    assert policy.check(tool, {"url": "http://example.com/"}) == Decision.ASK
