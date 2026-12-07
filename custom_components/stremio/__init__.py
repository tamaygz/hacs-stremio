"""The Stremio integration for Home Assistant.

This integration connects to Stremio and provides:
- Media player control
- Library sensors
- Continue watching tracking
- Apple TV handover support
- Custom Lovelace cards
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import CoreState, EVENT_HOMEASSISTANT_STARTED, HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_ADDON_STREAM_ORDER,
    CONF_STREAM_QUALITY_PREFERENCE,
    DEFAULT_STREAM_QUALITY_PREFERENCE,
    DOMAIN,
)
from .coordinator import StremioDataUpdateCoordinator
from .frontend import JSModuleRegistration
from .playback_tracker import async_stop_tracking
from .services import async_setup_services, async_unload_services
from .stremio_client import StremioAuthError, StremioClient, StremioConnectionError

_LOGGER = logging.getLogger(__name__)

# This integration is config entry only - no YAML configuration
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.MEDIA_PLAYER,
]


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Register frontend modules after Home Assistant startup.

    Args:
        hass: Home Assistant instance
    """
    module_register = JSModuleRegistration(hass)
    await module_register.async_register()
    _LOGGER.info("Stremio frontend resources registered")


def _apply_stream_options(client: StremioClient, entry: ConfigEntry) -> None:
    """Copy the options-flow stream preferences onto the client."""
    client.addon_order = entry.options.get(CONF_ADDON_STREAM_ORDER)
    client.quality_preference = entry.options.get(
        CONF_STREAM_QUALITY_PREFERENCE, DEFAULT_STREAM_QUALITY_PREFERENCE
    )


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Stremio component.

    Args:
        hass: Home Assistant instance
        config: Configuration dict

    Returns:
        True if setup was successful
    """
    hass.data.setdefault(DOMAIN, {})

    async def _setup_frontend(_event: object = None) -> None:
        """Set up frontend after HA is started."""
        await _async_register_frontend(hass)

    # If HA is already running, register immediately
    if hass.state == CoreState.running:
        await _setup_frontend()
    else:
        # Otherwise, wait for STARTED event
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _setup_frontend)

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Stremio from a config entry.

    Args:
        hass: Home Assistant instance
        entry: Config entry to set up

    Returns:
        True if setup was successful

    Raises:
        ConfigEntryAuthFailed: When authentication fails
        ConfigEntryNotReady: When connection fails
    """
    _LOGGER.info("Setting up Stremio integration for %s", entry.unique_id)

    # Get credentials from config entry
    email = entry.data[CONF_EMAIL]
    password = entry.data[CONF_PASSWORD]

    # Get shared aiohttp session from Home Assistant
    session = async_get_clientsession(hass)

    # Initialize Stremio client with shared session
    client = StremioClient(email=email, password=password, session=session)
    _apply_stream_options(client, entry)

    try:
        # Test authentication
        await client.async_authenticate()
        _LOGGER.info("Successfully authenticated with Stremio")

    except StremioAuthError as err:
        _LOGGER.error("Authentication failed: %s", err)
        raise ConfigEntryAuthFailed(f"Authentication failed: {err}") from err

    except StremioConnectionError as err:
        _LOGGER.warning("Connection failed, will retry: %s", err)
        raise ConfigEntryNotReady(f"Connection failed: {err}") from err

    except Exception as err:
        _LOGGER.exception("Unexpected error during setup: %s", err)
        raise ConfigEntryNotReady(f"Unexpected error: {err}") from err

    # Create coordinator
    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=client,
        entry=entry,
    )

    # Perform initial data fetch
    await coordinator.async_config_entry_first_refresh()

    # Store coordinator and client in hass.data
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "coordinator": coordinator,
        "client": client,
    }

    # Forward the entry to platform setup
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Set up services (only once for the first entry)
    if len(hass.data[DOMAIN]) == 1:
        await async_setup_services(hass)

    # Register update listener for options flow
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    _LOGGER.info("Stremio integration setup complete")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry.

    Args:
        hass: Home Assistant instance
        entry: Config entry to unload

    Returns:
        True if unload was successful
    """
    _LOGGER.info("Unloading Stremio integration for %s", entry.unique_id)

    # Unload platforms
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    # Remove data from hass.data and cleanup client
    if unload_ok:
        data = hass.data[DOMAIN].pop(entry.entry_id)

        # Close the client to cleanup any resources
        client = data.get("client")
        if client:
            # Stop this entry's VLC trackers and let their final saves finish
            # while the client is still open
            await async_stop_tracking(hass, client)
            await client.async_close()

        # Unload services if no more entries
        if not hass.data[DOMAIN]:
            await async_unload_services(hass)

    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options update for config entry.

    This method is called when the user updates options through the UI.
    Instead of fully reloading, we update the coordinator with new options.

    Args:
        hass: Home Assistant instance
        entry: Config entry with updated options
    """
    _LOGGER.info("Updating Stremio integration options for %s", entry.unique_id)

    # Listener exists only while loaded; data may be gone if an unload ran first.
    data = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if data:
        data["coordinator"].update_options(entry)
        _apply_stream_options(data["client"], entry)
        _LOGGER.debug("Coordinator options updated successfully")
