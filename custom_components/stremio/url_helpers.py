"""URL helpers safe to use in log calls."""

from __future__ import annotations

from urllib.parse import urlsplit


def redact_url(url: str | None) -> str | None:
    """Return only the host of ``url`` for logging; never credentials, never raise."""
    if not url:
        return None
    try:
        return urlsplit(url).hostname
    except ValueError:
        return "<invalid url>"
