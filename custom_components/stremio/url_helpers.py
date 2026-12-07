"""URL helpers safe to use in log calls."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

# Any scheme://... run: stream links, and VLC links that embed them, carry tokens
_URL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://\S+")
_URL_REDACTED = "<redacted-url>"


def redact_url(url: str | None) -> str | None:
    """Return only the host of ``url`` for logging; never credentials, never raise."""
    if not url:
        return None
    try:
        return urlsplit(url).hostname
    except ValueError:
        return "<invalid url>"


def safe_error(err: BaseException | str) -> str:
    """Describe an error for logs and the UI without any URL it may contain."""
    if isinstance(err, BaseException):
        message, name = str(err), type(err).__name__
    else:
        message, name = err, ""
    message = _URL_RE.sub(_URL_REDACTED, message)
    if name and name not in ("HandoverError", "HomeAssistantError"):
        return f"{name}: {message}" if message else name
    return message
