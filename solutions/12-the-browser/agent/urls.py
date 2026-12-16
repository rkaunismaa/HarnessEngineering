"""Which URLs the browser may open and load."""
from __future__ import annotations

import re
from fnmatch import fnmatchcase
from urllib.parse import urlparse

_SCHEME = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")
_PARTS = re.compile(r"^([^:/]*)://([^/?#\\]*)(.*)$", re.DOTALL)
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


def _split(url: str) -> tuple[str, str, str] | None:
    """A URL's (or pattern's) scheme, host with port, and path with everything after it. None if
    it has no ``://``. The host ends where a browser thinks it does: at ``/``, ``?``, ``#`` or a
    backslash. No path means ``/``, as in a browser."""
    m = _PARTS.match(url)
    if m is None:
        return None
    scheme, host, path = m.groups()
    return scheme, host.rpartition("@")[2], path if path.startswith("/") else "/" + path


def url_allowed(url: str, patterns: list[str]) -> bool:
    """Does ``url`` match one of the allowlist patterns? The scheme, the host (with its port)
    and the path are matched separately, so a ``*`` in a pattern's host can't match a ``/`` and
    let in another site. In the path, ``*`` matches anything, including ``/``. The pattern
    ``*`` alone allows everything. ``about:blank`` (a new, empty page) is always allowed."""
    if url in ALWAYS_ALLOWED or "*" in patterns:
        return True
    parts = _split(url)
    return parts is not None and any(
        all(fnmatchcase(part, want) for part, want in zip(parts, wanted))
        for wanted in map(_split, patterns) if wanted is not None)
