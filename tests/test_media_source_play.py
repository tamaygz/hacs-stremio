"""Picking a stream in the media browser gives each kind of player what it can play."""

from unittest.mock import AsyncMock, MagicMock

from homeassistant.components import media_source
from homeassistant.components.media_source.const import MEDIA_SOURCE_DATA
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.stremio.const import DOMAIN
from custom_components.stremio.media_source import StremioMediaSource

URL = "https://debrid.example/dl/a%20b/file.mkv?token=x&sig=y"
STREAMS_ID = "media-source://stremio/streams/movie/tt0111161"


async def _setup(hass: HomeAssistant, entry) -> StremioMediaSource:
    assert await async_setup_component(hass, "media_source", {})
    source = StremioMediaSource(hass)
    hass.data[MEDIA_SOURCE_DATA][DOMAIN] = source
    coordinator = MagicMock()
    coordinator.data = {"library": [], "continue_watching": []}
    coordinator.client.async_get_streams = AsyncMock(
        return_value=[{"url": URL, "name": "Torrentio", "title": "1080p"}]
    )
    hass.data[DOMAIN] = {entry.entry_id: {"coordinator": coordinator}}
    return source


def _stream(browsed):
    return next(c for c in browsed.children if c.can_play)


async def test_other_players_get_the_plain_stream_url(hass: HomeAssistant, mock_config_entry):
    """HA's Apple TV plays media-source items as audio, so other players get the URL."""
    await _setup(hass, mock_config_entry)

    browsed = await media_source.async_browse_media(hass, STREAMS_ID)

    stream = _stream(browsed)
    assert stream.media_content_id == URL
    assert stream.media_content_type == "video/x-matroska"


async def test_stremio_player_keeps_the_media_source_id(hass: HomeAssistant, mock_config_entry):
    """The Stremio player needs the IMDb id for its handover, and resolve still works."""
    source = await _setup(hass, mock_config_entry)
    er.async_get(hass).async_get_or_create(
        "media_player", DOMAIN, "player", suggested_object_id="stremio"
    )

    item = media_source.MediaSourceItem.from_uri(hass, STREAMS_ID, "media_player.stremio")
    browsed = await source.async_browse_media(item)

    stream = _stream(browsed)
    assert stream.media_content_id.startswith("media-source://stremio/movie/tt0111161#")
    resolved = await media_source.async_resolve_media(hass, stream.media_content_id, None)
    assert resolved.url == URL
