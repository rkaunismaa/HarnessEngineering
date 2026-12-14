"""Which URLs the browser may open and load."""
from __future__ import annotations

import re
from fnmatch import fnmatchcase
from urllib.parse import urlparse

_SCHEME = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")
ALWAYS_ALLOWED = ("about:blank",)


def normalize_url(url: str) -> str:
    """Add ``https://`` to a URL written without a scheme (``example.com/x``). A host and port
    (``localhost:8000/x``) is not a scheme either."""
    m = _SCHEME.match(url)
    if m is None or url[m.end():m.end() + 1].isdigit():
        return f"https://{url}"
    return url


def check_url(url: str) -> str | None:
    """None if ``url`` is an http or https URL with a host; otherwise the error for the model.
    Parsed with urllib, not checked by prefix: ``javascript:``, ``file:`` and ``data:`` URLs
    run code or read local files, and a prefix check is easy to get wrong."""
    parsed = urlparse(normalize_url(url))
    if parsed.scheme not in ("http", "https"):
        return f"Error: only http and https URLs can be opened (got '{parsed.scheme}:')."
    if not parsed.hostname:
        return f"Error: '{url}' has no host name."
    return None


def url_allowed(url: str, patterns: list[str]) -> bool:
    """Does ``url`` match one of the allowlist patterns? ``*`` matches anything, including
    ``/``. ``about:blank`` (a new, empty page) is always allowed."""
    return url in ALWAYS_ALLOWED or any(fnmatchcase(url, p) for p in patterns)
