"""Tests for picking the handover target device."""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.stremio.apple_tv_handover import HandoverError, HandoverManager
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
