"""Tests for the testing dashboard helper."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.stremio.const import DOMAIN
from custom_components.stremio.dashboard_helper import get_testing_dashboard_config


async def test_dashboard_uses_registered_sensor_ids_for_second_account(hass: HomeAssistant):
    """A second account's sensors are found by unique_id, not guessed from the player ID."""
    entry = MockConfigEntry(domain=DOMAIN, entry_id="E2")
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "media_player", DOMAIN, "E2_player", config_entry=entry, suggested_object_id="stremio_2"
    )
    for key in ("library_count", "continue_watching_count"):
        registry.async_get_or_create(
            "sensor", DOMAIN, f"E2_{key}", config_entry=entry, suggested_object_id=f"stremio_{key}_2"
        )

    config = str(get_testing_dashboard_config(hass, "media_player.stremio_2"))

    assert "sensor.stremio_library_count_2" in config
    assert "sensor.stremio_continue_watching_count_2" in config
    assert "sensor.stremio_2_" not in config
