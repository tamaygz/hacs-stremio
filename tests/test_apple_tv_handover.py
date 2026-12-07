"""Tests for picking the handover target device."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.stremio.apple_tv_handover import (
    VLC_APP_ID,
    VLC_LAUNCH_CHECK,
    VLC_LAUNCH_RETRIES,
    HandoverError,
    HandoverManager,
    HandoverMethod,
)
from custom_components.stremio.const import CONF_APPLE_TV_ENTITY_ID
from custom_components.stremio.playback_helpers import _async_pick_device


def _add_player(hass: HomeAssistant, object_id: str, platform: str, name: str) -> str:
    entry = er.async_get(hass).async_get_or_create(
        "media_player", platform, object_id, suggested_object_id=object_id
    )
    hass.states.async_set(entry.entity_id, "idle", {"friendly_name": name})
    return entry.entity_id


@pytest.mark.asyncio
async def test_find_entity_ignores_non_apple_tv_substring_match(hass: HomeAssistant):
    """A speaker whose entity_id contains the name is not picked."""
    _add_player(hass, "living_room_speaker", "sonos", "Living Room Speaker")
    apple = _add_player(hass, "atv_lr", "apple_tv", "Living Room")

    manager = HandoverManager(hass)
    assert await manager._find_media_player_entity("Living Room") == apple


@pytest.mark.asyncio
async def test_find_entity_rejects_non_apple_tv_exact_match(hass: HomeAssistant):
    """An exact name match on another platform is still refused."""
    _add_player(hass, "living_room", "cast", "Living Room")

    with pytest.raises(HandoverError, match="Could not find a media_player entity"):
        await HandoverManager(hass)._find_media_player_entity("Living Room")


@pytest.mark.asyncio
async def test_find_entity_ambiguous_apple_tvs(hass: HomeAssistant):
    """Two Apple TVs with the same name require the entity_id."""
    first = _add_player(hass, "atv_one", "apple_tv", "Living Room")
    second = _add_player(hass, "atv_two", "apple_tv", "living room ")

    with pytest.raises(HandoverError, match="Several Apple TVs") as err:
        await HandoverManager(hass)._find_media_player_entity("Living Room")
    assert first in str(err.value) and second in str(err.value)


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["vlc", "direct"])
async def test_vlc_and_direct_refuse_non_apple_tv_entity(hass: HomeAssistant, method):
    """An explicit entity from another integration is refused before anything is sent."""
    speaker = _add_player(hass, "lounge", "music_assistant", "Lounge")
    manager = HandoverManager(hass)
    manager.handover_via_vlc = AsyncMock()
    manager.handover_direct = AsyncMock()

    with pytest.raises(HandoverError, match="music_assistant, not apple_tv"):
        await manager.handover(speaker, "https://example.com/a.mkv", method=method)
    manager.handover_via_vlc.assert_not_called()
    manager.handover_direct.assert_not_called()


@pytest.mark.asyncio
async def test_auto_to_vlc_refuses_non_apple_tv_entity(hass: HomeAssistant):
    """auto picks VLC for MKV, so the same check applies."""
    speaker = _add_player(hass, "lounge", "music_assistant", "Lounge")
    manager = HandoverManager(hass)
    manager.handover_via_vlc = AsyncMock()

    with pytest.raises(HandoverError, match="not apple_tv"):
        await manager.handover(speaker, "https://example.com/a.mkv", method="auto")
    manager.handover_via_vlc.assert_not_called()


@pytest.mark.asyncio
async def test_airplay_allows_entity_from_another_integration(hass: HomeAssistant):
    """AirPlay uses the device name via pyatv, so the entity's platform doesn't matter."""
    speaker = _add_player(hass, "lounge", "music_assistant", "Lounge")
    manager = HandoverManager(hass)
    manager.handover_via_airplay = AsyncMock()
    manager._entity_id_to_device_name = AsyncMock(return_value="Lounge")

    with patch("custom_components.stremio.apple_tv_handover.PYATV_AVAILABLE", True):
        result = await manager.handover(
            speaker, "https://example.com/a.m3u8", method="airplay"
        )

    assert result["method"] == "airplay"
    manager.handover_via_airplay.assert_awaited_once()


@pytest.mark.asyncio
async def test_vlc_accepts_apple_tv_entity(hass: HomeAssistant):
    """An Apple TV integration entity goes through to the VLC handover."""
    apple = _add_player(hass, "lounge_atv", "apple_tv", "Lounge")
    manager = HandoverManager(hass)
    manager.handover_via_vlc = AsyncMock()

    result = await manager.handover(apple, "https://example.com/a.mkv", method="vlc")

    assert result["entity_id"] == apple
    manager.handover_via_vlc.assert_awaited_once()


@pytest.mark.asyncio
async def test_pick_device_single_discovered():
    """One discovered device is used without configuration."""
    manager = MagicMock()
    manager.discover_apple_tv_devices = AsyncMock(return_value={"Bedroom": "id1"})
    assert await _async_pick_device(manager, {}, "airplay") == "Bedroom"


@pytest.mark.asyncio
async def test_pick_device_several_discovered_raises():
    """Several discovered devices are never guessed between."""
    manager = MagicMock()
    manager.discover_apple_tv_devices = AsyncMock(
        return_value={"Living Room TV": "id1", "Bedroom TV": "id2"}
    )
    with pytest.raises(HomeAssistantError, match="Living Room TV, Bedroom TV"):
        await _async_pick_device(manager, {}, "airplay")


async def test_pick_device_uses_configured_entity_before_discovery():
    """AirPlay with only an entity configured never falls back to discovery."""
    manager = MagicMock()
    manager.discover_apple_tv_devices = AsyncMock(
        return_value={"Living Room TV": "id1", "Bedroom TV": "id2"}
    )
    options = {CONF_APPLE_TV_ENTITY_ID: "media_player.bedroom_tv"}
    assert await _async_pick_device(manager, options, "airplay") == "media_player.bedroom_tv"
    manager.discover_apple_tv_devices.assert_not_called()


@pytest.mark.parametrize(
    ("url", "valid"),
    [
        ("https://cdn.example.com/v.mkv?redirect=localhost", True),
        ("http://192.168.1.5:8080/v.mkv", True),
        ("https://cdn.example.com/v?ip=127.0.0.1", True),
        ("http://localhost:11470/v.mkv", False),
        ("http://127.0.0.1/v.mkv", False),
        ("http://[::1]/v.mkv", False),
        ("http://[::1/v.mkv", False),
        ("ftp://host/v.mkv", False),
    ],
)
def test_validate_stream_url_checks_the_host_not_the_text(url: str, valid: bool):
    """Loopback is judged from the parsed host; errors never echo the URL."""
    ok, error = HandoverManager.validate_stream_url(url)
    assert ok is valid
    if not ok:
        assert "v.mkv" not in error


VLC_PREFIX = "vlc-x-callback://x-callback-url/stream?url="
HANDOVER_LOGGER = "custom_components.stremio.apple_tv_handover"


def _manager() -> HandoverManager:
    return HandoverManager(MagicMock())


class TestGenerateVlcDeepLink:
    """Tests for the VLC x-callback link."""

    def test_uses_x_callback_scheme(self):
        link = _manager().generate_vlc_deep_link("https://example.com/a.mkv")
        assert link.startswith(VLC_PREFIX)

    @pytest.mark.parametrize("char", ["/", "?", "&", "=", ":"])
    def test_encodes_reserved_characters(self, char):
        url = f"https://example.com/a{char}b"
        encoded = _manager().generate_vlc_deep_link(url)[len(VLC_PREFIX) :]
        assert char not in encoded

    def test_round_trips_through_query_string(self):
        url = "https://host/path/file.mkv?token=a&b=c:d/e+f%20g"
        link = _manager().generate_vlc_deep_link(url)
        assert parse_qs(urlsplit(link).query)["url"] == [url]

    def test_debug_log_has_length_not_url(self, caplog):
        caplog.set_level(logging.DEBUG, logger=HANDOVER_LOGGER)
        url = "https://debrid.example/SECRETPATH/movie.mkv?token=SECRETQUERY"
        link = _manager().generate_vlc_deep_link(url)

        assert "SECRETPATH" not in caplog.text
        assert "SECRETQUERY" not in caplog.text
        assert str(len(link)) in caplog.text


class TestHandoverViaVlcLogging:
    """Stream URLs must not reach the logs during a VLC handover."""

    async def test_handover_logs_no_path_or_query(self, caplog):
        hass = MagicMock()
        hass.states.get.return_value = MagicMock()
        hass.services.async_call = AsyncMock()
        caplog.set_level(logging.DEBUG, logger=HANDOVER_LOGGER)

        url = "https://debrid.example/SECRETPATH/movie.mkv?token=SECRETQUERY"
        await HandoverManager(hass).handover_via_vlc(
            "media_player.bedroom_apple_tv", url
        )

        assert "SECRETPATH" not in caplog.text
        assert "SECRETQUERY" not in caplog.text
        media_content_id = hass.services.async_call.call_args.args[2][
            "media_content_id"
        ]
        assert media_content_id.startswith(VLC_PREFIX)


class TestRecommendedMethod:
    """Tests for auto method selection."""

    @pytest.mark.parametrize("pyatv_available", [True, False])
    @pytest.mark.parametrize("url", ["https://x/a.mkv", "https://x/a.webm"])
    def test_mkv_and_webm_use_vlc(self, url, pyatv_available):
        with patch(
            "custom_components.stremio.apple_tv_handover.PYATV_AVAILABLE",
            pyatv_available,
        ):
            assert _manager().get_recommended_method(url) == HandoverMethod.VLC

    def test_hls_still_uses_airplay_when_pyatv_available(self):
        with patch("custom_components.stremio.apple_tv_handover.PYATV_AVAILABLE", True):
            assert (
                _manager().get_recommended_method("https://x/a.m3u8")
                == HandoverMethod.AIRPLAY
            )


def _vlc_hass(states):
    """Hass mock whose entity state walks through `states` on each read.

    Each entry is a state string or a (state, app_id) tuple.
    """
    hass = MagicMock()
    seq = iter(states)
    last = {"value": states[-1]}

    def _get(_entity_id):
        try:
            last["value"] = next(seq)
        except StopIteration:
            pass
        value = last["value"]
        state, app_id = value if isinstance(value, tuple) else (value, None)
        return MagicMock(state=state, attributes={"app_id": app_id})

    hass.states.get.side_effect = _get
    hass.services.async_call = AsyncMock()
    return hass


class TestHandoverViaVlcErrors:
    """VLC handover failures name the target but never the link."""

    async def test_error_has_entity_but_no_url(self, caplog):
        hass = _vlc_hass(["idle"])
        hass.services.async_call.side_effect = RuntimeError(
            "Could not resolve ['vlc-x-callback://x-callback-url/stream?url=SECRET']"
        )
        caplog.set_level(logging.DEBUG, logger=HANDOVER_LOGGER)
        with pytest.raises(HandoverError) as err:
            await HandoverManager(hass).handover_via_vlc(
                "media_player.media_apple_tv", "https://debrid.example/SECRET/a.mkv"
            )
        assert "media_player.media_apple_tv" in str(err.value)
        assert "://" not in str(err.value)
        assert "SECRET" not in str(err.value)
        assert "SECRET" not in caplog.text


class TestHandoverViaVlcWake:
    """A sleeping Apple TV is woken, and VLC waits for it to settle."""

    async def test_awake_apple_tv_is_not_turned_on(self):
        hass = _vlc_hass(["idle"])
        with patch("asyncio.sleep", AsyncMock()) as sleep:
            await HandoverManager(hass).handover_via_vlc(
                "media_player.media_apple_tv", "https://files.example/a.mp4"
            )
        services = [c.args[1] for c in hass.services.async_call.call_args_list]
        assert services == ["play_media"]
        sleep.assert_not_called()

    async def test_sleeping_apple_tv_is_woken_before_vlc(self):
        # off on the initial check, off once while waking, awake, then VLC opens
        hass = _vlc_hass(["off", "off", "idle", ("playing", VLC_APP_ID)])
        with patch("asyncio.sleep", AsyncMock()) as sleep:
            await HandoverManager(hass).handover_via_vlc(
                "media_player.media_apple_tv",
                "https://files.example/a.mp4",
                wake_delay=3,
            )
        services = [c.args[1] for c in hass.services.async_call.call_args_list]
        assert services == ["turn_on", "play_media"]
        # one poll second while still off, the settle delay, one VLC check
        assert [c.args[0] for c in sleep.call_args_list] == [1, 3, 1]

    @pytest.mark.parametrize("between", ["unavailable", "unknown"])
    async def test_keeps_waiting_through_indeterminate_states(self, between):
        # turn_on often drops the entity to unavailable while it reconnects;
        # that isn't "awake", so keep polling until it really is
        hass = _vlc_hass(["off", between, between, "idle", ("playing", VLC_APP_ID)])
        with patch("asyncio.sleep", AsyncMock()) as sleep:
            await HandoverManager(hass).handover_via_vlc(
                "media_player.media_apple_tv",
                "https://files.example/a.mp4",
                wake_delay=3,
            )
        services = [c.args[1] for c in hass.services.async_call.call_args_list]
        assert services == ["turn_on", "play_media"]
        # two poll seconds while indeterminate, the settle delay, one VLC check
        assert [c.args[0] for c in sleep.call_args_list] == [1, 1, 3, 1]

    async def test_launch_resent_when_vlc_does_not_open(self):
        # awake, but tvOS drops the first launch; VLC opens after the resend
        hass = _vlc_hass(
            ["off", "idle"] + ["idle"] * VLC_LAUNCH_CHECK + [("playing", VLC_APP_ID)]
        )
        with patch("asyncio.sleep", AsyncMock()):
            await HandoverManager(hass).handover_via_vlc(
                "media_player.media_apple_tv", "https://files.example/a.mp4"
            )
        services = [c.args[1] for c in hass.services.async_call.call_args_list]
        assert services == ["turn_on", "play_media", "play_media"]

    async def test_launch_retries_are_limited(self):
        hass = _vlc_hass(["off", "idle"])
        with patch("asyncio.sleep", AsyncMock()):
            await HandoverManager(hass).handover_via_vlc(
                "media_player.media_apple_tv", "https://files.example/a.mp4"
            )
        services = [c.args[1] for c in hass.services.async_call.call_args_list]
        assert services == ["turn_on"] + ["play_media"] * (1 + VLC_LAUNCH_RETRIES)

    async def test_wake_timeout_still_tries_vlc(self, caplog):
        hass = _vlc_hass(["standby"])
        caplog.set_level(logging.WARNING, logger=HANDOVER_LOGGER)
        with patch("asyncio.sleep", AsyncMock()), patch(
            "custom_components.stremio.apple_tv_handover.WAKE_TIMEOUT", 0
        ):
            await HandoverManager(hass).handover_via_vlc(
                "media_player.media_apple_tv",
                "https://files.example/a.mp4",
                wake_delay=0,
            )
        services = [c.args[1] for c in hass.services.async_call.call_args_list]
        assert services[:2] == ["turn_on", "play_media"]
        assert "isn't reporting awake" in caplog.text

    async def test_turn_on_failure_has_no_url(self):
        hass = _vlc_hass(["off"])
        hass.services.async_call.side_effect = RuntimeError("boom https://x.example/T")
        with pytest.raises(HandoverError) as err:
            await HandoverManager(hass).handover_via_vlc(
                "media_player.media_apple_tv", "https://files.example/a.mp4"
            )
        assert "Could not turn on" in str(err.value)
        assert "://" not in str(err.value)
