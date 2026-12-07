"""Tests for log-safe URL redaction."""

from homeassistant.exceptions import HomeAssistantError

from custom_components.stremio.url_helpers import redact_url, safe_error


def test_redact_url_strips_credentials_and_port() -> None:
    assert redact_url("http://u:p@host.tld:8080/x?token=abc") == "host.tld"


def test_redact_url_malformed_does_not_raise() -> None:
    assert redact_url("http://[::1/x") == "<invalid url>"


def test_redact_url_empty() -> None:
    assert redact_url(None) is None
    assert redact_url("") is None


def test_safe_error_removes_urls() -> None:
    err = RuntimeError(
        "boom vlc-x-callback://x-callback-url/stream?url=https%3A%2F%2Fh%2FTOKEN "
        "and https://debrid.example/SECRET/a.mkv"
    )
    out = safe_error(err)
    assert "TOKEN" not in out
    assert "SECRET" not in out
    assert out.startswith("RuntimeError: boom <redacted-url>")


def test_safe_error_keeps_plain_handover_messages() -> None:
    assert safe_error(HomeAssistantError("Entity not found")) == "Entity not found"
    assert safe_error("see http://x/y") == "see <redacted-url>"
