"""Best-effort post-handover playback sync helpers using ``StremioClient``."""

from __future__ import annotations

import logging

from .stremio_client import StremioAuthError, StremioClient, StremioConnectionError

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
