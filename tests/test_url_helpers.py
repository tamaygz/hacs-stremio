"""Tests for log-safe URL redaction."""

from custom_components.stremio.url_helpers import redact_url


def test_redact_url_strips_credentials_and_port() -> None:
    assert redact_url("http://u:p@host.tld:8080/x?token=abc") == "host.tld"


def test_redact_url_malformed_does_not_raise() -> None:
    assert redact_url("http://[::1/x") == "<invalid url>"


def test_redact_url_empty() -> None:
    assert redact_url(None) is None
    assert redact_url("") is None
