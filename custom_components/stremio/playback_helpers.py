"""Shared playback helpers: the Apple TV handover and post-handover state sync."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .apple_tv_handover import DEFAULT_WAKE_DELAY, HandoverError, HandoverManager
from .const import (
    CONF_APPLE_TV_CREDENTIALS,
    CONF_APPLE_TV_DEVICE,
    CONF_APPLE_TV_ENTITY_ID,
    CONF_APPLE_TV_IDENTIFIER,
    CONF_HANDOVER_METHOD,
    DEFAULT_HANDOVER_METHOD,
    DOMAIN,
)
from .playback_tracker import (
    TrackedMedia,
    async_start_tracking,
    vlc_position,
    vlc_title,
)
from .stremio_client import StremioAuthError, StremioClient, StremioConnectionError
from .url_helpers import safe_error

if TYPE_CHECKING:
    from .coordinator import StremioDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_update_playback_state_after_handover(
    client: StremioClient,
    media_id: str | None,
    media_type: str | None,
    season: int | None,
    episode: int | None,
    progress: int | None,
    duration: int | None,
) -> None:
    """Mark the handed-over item as currently watching; never raise."""
    if not media_id:
        return

    try:
        await client.async_set_currently_watching(
            media_id=media_id,
            media_type=media_type or "movie",
            season=season,
            episode=episode,
            progress=progress,
            duration=duration,
        )
    except (StremioAuthError, StremioConnectionError, ValueError) as err:
        _LOGGER.warning("Failed to update playback state after handover: %s", err)


async def _async_pick_device(
    manager: HandoverManager, options: Mapping[str, Any], method: str
) -> str:
    """Pick the handover target from the entry options, else by discovery."""
    configured_entity = options.get(CONF_APPLE_TV_ENTITY_ID, "")
    configured_device = options.get(CONF_APPLE_TV_DEVICE, "")
    if method in ("vlc", "direct") and configured_entity:
        return configured_entity
    if configured_device:
        return configured_device
    if configured_entity:
        # The manager maps an entity to its AirPlay device name
        return configured_entity

    devices = await manager.discover_apple_tv_devices(timeout=5)
    if not devices:
        raise HomeAssistantError(
            "No Apple TV found; configure the target device in the integration options"
        )
    if len(devices) > 1:
        raise HomeAssistantError(
            "Several Apple TVs found ("
            + ", ".join(devices)
            + "); configure the target device in the integration options"
        )
    return next(iter(devices))


def _async_track_vlc_progress(
    hass: HomeAssistant,
    coordinator: StremioDataUpdateCoordinator,
    client: StremioClient,
    entity_id: str,
    media_info: Mapping[str, Any],
    title_before: str | None,
    position_before: float | None,
) -> None:
    """Follow VLC on the Apple TV and save its position to Stremio."""
    media_id = media_info.get("imdb_id")
    media_type = media_info.get("type") or "movie"
    season = media_info.get("season")
    episode = media_info.get("episode")
    if not media_id:
        _LOGGER.debug("No media_id for the handover; progress isn't saved to Stremio")
        return
    if media_type == "series" and (season is None or episode is None):
        _LOGGER.info("Series handover without season/episode; progress isn't saved")
        return

    # Where Stremio says this title (or episode) was stopped, if anywhere
    saved_position = 0
    for item in (coordinator.data or {}).get("continue_watching") or []:
        if item.get("imdb_id") == media_id and (
            media_type != "series"
            or (item.get("season"), item.get("episode")) == (season, episode)
        ):
            saved_position = item.get("progress") or 0
            break

    async_start_tracking(
        hass,
        client,
        entity_id,
        TrackedMedia(media_id, media_type, season, episode, saved_position),
        title_before=title_before,
        on_saved=lambda: hass.async_create_task(coordinator.async_request_refresh()),
        position_before=position_before,
    )


async def async_handover(
    hass: HomeAssistant,
    coordinator: StremioDataUpdateCoordinator,
    client: StremioClient,
    entry: ConfigEntry | None,
    *,
    device_id: str | None = None,
    media_id: str | None = None,
    stream_url: str | None = None,
    media_type: str = "movie",
    season: int | None = None,
    episode: int | None = None,
    method: str | None = None,
    media_info: dict[str, Any] | None = None,
    wake_delay: float = DEFAULT_WAKE_DELAY,
    track_progress: bool = True,
) -> None:
    """Hand a stream over to an Apple TV and record it as now playing.

    Without media_id/stream_url the coordinator's current_watching item is used.
    Without device_id the target comes from the entry options or discovery;
    an explicit device_id that doesn't exist is an error, never a fallback.
    media_info (title, poster, progress...) is what gets recorded as now playing;
    without it a minimal one is built from media_id/type/season/episode.
    wake_delay is how long VLC waits after waking a sleeping Apple TV.
    With track_progress, a VLC handover with a media_id saves VLC's position
    on the Apple TV back to Stremio while it plays.

    Raises:
        ServiceValidationError: Nothing to hand over.
        HomeAssistantError: Stream lookup or the handover itself failed.
    """
    options: Mapping[str, Any] = entry.options if entry else {}
    chosen_method: str = method or options.get(
        CONF_HANDOVER_METHOD, DEFAULT_HANDOVER_METHOD
    )

    if (
        device_id is not None
        and device_id.startswith("media_player.")
        and hass.states.get(device_id) is None
    ):
        # Never fall back to another TV for an explicit target (a typo or a
        # renamed entity): the stream would play somewhere unexpected
        raise ServiceValidationError(
            f"Apple TV entity {device_id} not found",
            translation_domain=DOMAIN,
            translation_key="apple_tv_entity_not_found",
            translation_placeholders={"entity_id": device_id},
        )

    media_info = media_info or {
        "imdb_id": media_id,
        "type": media_type,
        "season": season,
        "episode": episode,
    }

    if not stream_url:
        if not media_id:
            if coordinator.data is None:
                raise ServiceValidationError(
                    "Coordinator data not available",
                    translation_domain=DOMAIN,
                    translation_key="no_data_available",
                )
            current = coordinator.data.get("current_watching")
            if not current:
                raise ServiceValidationError(
                    "No media_id provided and nothing currently watching",
                    translation_domain=DOMAIN,
                    translation_key="no_media_for_handover",
                )
            media_id = current.get("imdb_id")
            media_type = current.get("type", "movie")
            season = current.get("season")
            episode = current.get("episode")
            media_info = {
                "title": current.get("title"),
                "type": media_type,
                "imdb_id": media_id,
                "poster": current.get("poster"),
                "year": current.get("year"),
                "season": season,
                "episode": episode,
                "episode_title": current.get("episode_title"),
                "progress": current.get("progress", 0),
                "duration": current.get("duration", 0),
                "progress_percent": current.get("progress_percent", 0),
                "time_offset": current.get("time_offset", 0),
            }

        # The client already applies addon order and quality preference.
        try:
            streams = await client.async_get_streams(
                media_id=media_id or "",
                media_type=media_type,
                season=season,
                episode=episode,
            )
        except StremioConnectionError as err:
            raise HomeAssistantError(
                f"Failed to get stream URL: {safe_error(err)}"
            ) from err
        if streams:
            stream_url = streams[0].get("url")

    if not stream_url:
        raise ServiceValidationError(
            "Could not determine stream URL",
            translation_domain=DOMAIN,
            translation_key="no_stream_url",
        )

    title = media_info.get("title")
    if not title and coordinator.data:
        current = coordinator.data.get("current_watching")
        if current and current.get("title"):
            title = media_info["title"] = current["title"]

    manager = HandoverManager(
        hass,
        credentials=options.get(CONF_APPLE_TV_CREDENTIALS),
        device_identifier=options.get(CONF_APPLE_TV_IDENTIFIER),
    )

    try:
        if device_id is None:
            device_id = await _async_pick_device(manager, options, chosen_method)
        # VLC's file and position before the handover, so the tracker doesn't
        # mistake the previous file for the new one
        state_before = hass.states.get(device_id)
        title_before = vlc_title(state_before)
        position_before = vlc_position(state_before)
        _LOGGER.info(
            "Handover to Apple TV: device=%s, media=%s, method=%s",
            device_id,
            media_id,
            chosen_method,
        )
        result = await manager.handover(
            device_identifier=device_id,
            stream_url=stream_url,
            method=chosen_method,
            title=title,
            wake_delay=wake_delay,
        )
    except HandoverError as err:
        raise HomeAssistantError(f"Handover failed: {safe_error(err)}") from err
    _LOGGER.info("Handover result: %s", result)

    coordinator.set_current_media(media_info, stream_url)
    if track_progress and result.get("method") == "vlc":
        _async_track_vlc_progress(
            hass,
            coordinator,
            client,
            result["entity_id"],
            media_info,
            title_before,
            position_before,
        )
    await async_update_playback_state_after_handover(
        client=client,
        media_id=media_id,
        media_type=media_info.get("type"),
        season=media_info.get("season"),
        episode=media_info.get("episode"),
        progress=media_info.get("progress"),
        duration=media_info.get("duration"),
    )
    # Playback events come from the coordinator only; never put stream_url
    # (may embed debrid API keys) on the event bus.
    coordinator.schedule_refresh_after_playback()
