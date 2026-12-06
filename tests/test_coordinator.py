"""Tests for Stremio DataUpdateCoordinator."""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util

from custom_components.stremio.const import (
    CONF_APPLE_TV_ENTITY_ID,
    DEFAULT_PLAYER_SCAN_INTERVAL,
    EVENT_RESUME_AVAILABLE,
)
from custom_components.stremio.coordinator import StremioDataUpdateCoordinator
from custom_components.stremio.stremio_client import (
    StremioAuthError,
    StremioClient,
    StremioConnectionError,
)

from tests.conftest import (
    MOCK_LIBRARY_ITEMS,
    MOCK_CONTINUE_WATCHING,
    MOCK_CURRENT_MEDIA,
    MOCK_USER_DATA,
)

# "Currently watching" needs a lastWatched inside the coordinator's window.
NOW_ISO = dt_util.utcnow().isoformat()


@pytest.fixture
def mock_stremio_client_for_coordinator():
    """Create a mock Stremio API client for coordinator tests."""
    client = AsyncMock()
    client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    client.async_get_library_and_continue_watching = AsyncMock(
        return_value=(MOCK_LIBRARY_ITEMS, MOCK_CONTINUE_WATCHING)
    )
    return client


@pytest.mark.asyncio
async def test_coordinator_init(
    hass: HomeAssistant, mock_config_entry, mock_stremio_client_for_coordinator
):
    """Test coordinator initialization."""
    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_stremio_client_for_coordinator,
        entry=mock_config_entry,
    )

    assert coordinator.client == mock_stremio_client_for_coordinator
    assert coordinator.update_interval == timedelta(
        seconds=DEFAULT_PLAYER_SCAN_INTERVAL
    )


@pytest.mark.asyncio
async def test_coordinator_fetch_data_success(
    hass: HomeAssistant, mock_config_entry, mock_stremio_client_for_coordinator
):
    """Test successful data fetch."""
    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_stremio_client_for_coordinator,
        entry=mock_config_entry,
    )

    data = await coordinator._async_update_data()

    assert "library" in data
    assert "continue_watching" in data
    assert data["library"] == MOCK_LIBRARY_ITEMS
    assert data["continue_watching"] == MOCK_CONTINUE_WATCHING
    assert data["library_count"] == len(MOCK_LIBRARY_ITEMS)


@pytest.mark.asyncio
async def test_coordinator_fetch_data_connection_failure(
    hass: HomeAssistant, mock_config_entry
):
    """Test data fetch failure handling."""
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(
        side_effect=StremioConnectionError("Network error")
    )

    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_client,
        entry=mock_config_entry,
    )

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()


@pytest.mark.asyncio
async def test_coordinator_fetch_data_auth_failure(
    hass: HomeAssistant, mock_config_entry
):
    """Test authentication failure handling."""
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(
        side_effect=StremioAuthError("Invalid credentials")
    )

    mock_config_entry.async_start_reauth = MagicMock()

    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_client,
        entry=mock_config_entry,
    )

    # Verify entry is set
    assert coordinator.config_entry is not None
    assert coordinator.config_entry == mock_config_entry

    # Call update which should raise and trigger reauth
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
    mock_config_entry.async_start_reauth.assert_called_once_with(hass)


@pytest.mark.asyncio
async def test_coordinator_library_sync(
    hass: HomeAssistant, mock_config_entry, mock_stremio_client_for_coordinator
):
    """Test library synchronization logic."""
    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_stremio_client_for_coordinator,
        entry=mock_config_entry,
    )

    # First fetch
    data = await coordinator._async_update_data()
    library_count = data.get("library_count", 0)

    # Verify library was fetched
    assert library_count == len(MOCK_LIBRARY_ITEMS)
    mock_stremio_client_for_coordinator.async_get_library_and_continue_watching.assert_called_once()


@pytest.mark.asyncio
async def test_coordinator_current_watching_detection(
    hass: HomeAssistant, mock_config_entry
):
    """Test current watching detection logic."""
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    mock_client.async_get_library_and_continue_watching = AsyncMock(
        return_value=(
            [],
            [
                {
                    "title": "Test Movie",
                    "type": "movie",
                    "progress": 1800,  # 30 minutes
                    "duration": 7200,  # 2 hours
                    "imdb_id": "tt1234567",
                    "watched_at": NOW_ISO,
                }
            ],
        )
    )

    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_client,
        entry=mock_config_entry,
    )

    data = await coordinator._async_update_data()

    # Should have current watching (progress 25% < 95%)
    assert data.get("current_watching") is not None
    assert data["current_watching"]["title"] == "Test Movie"
    assert data["current_watching"]["progress_percent"] == 25.0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("age", "is_current"), [(timedelta(weeks=3), False), (timedelta(minutes=2), True)]
)
async def test_coordinator_current_watching_requires_recent_watch(
    hass: HomeAssistant, mock_config_entry, age, is_current
):
    """An unfinished title only counts as current if watched in the last 10 minutes."""
    item = {
        "title": "Test Movie",
        "type": "movie",
        "progress": 2880,
        "duration": 7200,
        "imdb_id": "tt1234567",
        "watched_at": (dt_util.utcnow() - age).isoformat(),
    }
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    mock_client.async_get_library_and_continue_watching = AsyncMock(
        return_value=([], [item])
    )
    coordinator = StremioDataUpdateCoordinator(
        hass=hass, client=mock_client, entry=mock_config_entry
    )

    resume = []
    hass.bus.async_listen(EVENT_RESUME_AVAILABLE, resume.append)
    data = await coordinator._async_update_data()
    await hass.async_block_till_done()

    assert (data["current_watching"] is not None) is is_current
    assert data["last_watched"]["imdb_id"] == "tt1234567"
    # Old or not, an unfinished title can still be resumed
    assert resume and resume[0].data["time_offset"] == 2880


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("progress", "duration", "is_current"),
    [
        (0, 7200, True),  # just handed over: Stremio holds a 1 ms placeholder
        (0, 0, True),  # never played in Stremio: duration unknown
        (7000, 7200, False),  # finished
    ],
)
async def test_coordinator_just_started_title_is_current(
    hass: HomeAssistant, mock_config_entry, progress, duration, is_current
):
    """A title seen just now is current even before it has any progress."""
    older = {
        "title": "Older Movie",
        "type": "movie",
        "progress": 2880,
        "duration": 7200,
        "imdb_id": "tt0000001",
        "watched_at": (dt_util.utcnow() - timedelta(days=2)).isoformat(),
    }
    fresh = {
        "title": "Fresh Movie",
        "type": "movie",
        "progress": progress,
        "duration": duration,
        "imdb_id": "tt0000002",
        "watched_at": NOW_ISO,
    }
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    mock_client.async_get_library_and_continue_watching = AsyncMock(
        return_value=([], [older, fresh])
    )
    coordinator = StremioDataUpdateCoordinator(
        hass=hass, client=mock_client, entry=mock_config_entry
    )

    data = await coordinator._async_update_data()

    current = data["current_watching"]
    assert (current is not None and current["imdb_id"] == "tt0000002") is is_current
    if not is_current:
        assert current is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("tv_state", "is_current"), [("playing", True), ("idle", False)])
async def test_handed_over_title_stays_current_while_apple_tv_plays(
    hass: HomeAssistant, mock_config_entry, tv_state, is_current
):
    """Stremio stops updating lastWatched after a handover; the Apple TV state decides."""
    hass.config_entries.async_update_entry(
        mock_config_entry,
        options={**mock_config_entry.options, CONF_APPLE_TV_ENTITY_ID: "media_player.living_room"},
    )
    hass.states.async_set("media_player.living_room", tv_state)
    item = {
        "title": "Handed Over",
        "type": "movie",
        "progress": 0,
        "duration": 7200,
        "imdb_id": "tt0000003",
        "watched_at": (dt_util.utcnow() - timedelta(minutes=40)).isoformat(),
    }
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    mock_client.async_get_library_and_continue_watching = AsyncMock(
        return_value=([], [item])
    )
    coordinator = StremioDataUpdateCoordinator(
        hass=hass, client=mock_client, entry=mock_config_entry
    )
    coordinator.set_current_media({"title": "Handed Over", "imdb_id": "tt0000003"})

    data = await coordinator._async_update_data()

    assert (data["current_watching"] is not None) is is_current


@pytest.mark.asyncio
async def test_resume_available_fires_only_when_item_changes(
    hass: HomeAssistant, mock_config_entry
):
    """resume_available fires once per resumable item, not on every poll."""
    coordinator = StremioDataUpdateCoordinator(
        hass=hass, client=AsyncMock(), entry=mock_config_entry
    )
    resume = []
    hass.bus.async_listen(EVENT_RESUME_AVAILABLE, resume.append)

    def poll(imdb_id, percent=40):
        item = {"imdb_id": imdb_id, "title": imdb_id, "progress_percent": percent}
        coordinator._fire_events({"resume_item": item} if imdb_id else {})

    poll("tt1")
    poll("tt1", 50)  # same item, more progress: no event
    poll("tt2")
    poll(None)
    poll("tt2")
    await hass.async_block_till_done()

    assert [e.data["media_id"] for e in resume] == ["tt1", "tt2", "tt2"]


@pytest.mark.asyncio
async def test_coordinator_enriches_last_watched_without_current_watching(
    hass: HomeAssistant, mock_config_entry
):
    """Test series enrichment when there is no active current_watching item."""
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    mock_client.async_get_library_and_continue_watching = AsyncMock(
        return_value=(
            [],
            [
                {
                    "title": "Breaking Bad",
                    "type": "series",
                    "progress": 3600,
                    "duration": 3600,
                    "season": 1,
                    "episode": 2,
                    "imdb_id": "tt0903747",
                    "watched_at": "2024-01-01T12:00:00Z",
                }
            ],
        )
    )
    mock_client.async_get_series_metadata = AsyncMock(
        return_value={
            "seasons": [
                {
                    "number": 1,
                    "episodes": [
                        {"number": 1, "title": "Pilot"},
                        {"number": 2, "title": "Cat's in the Bag..."},
                    ],
                }
            ]
        }
    )

    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_client,
        entry=mock_config_entry,
    )

    data = await coordinator._async_update_data()

    assert data["current_watching"] is None
    assert data["last_watched"] is not None
    assert data["last_watched"]["episode_title"] == "Cat's in the Bag..."


@pytest.mark.asyncio
async def test_coordinator_caches_series_metadata_across_polls(
    hass: HomeAssistant, mock_config_entry
):
    """Series metadata is fetched once while the series stays current."""
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    mock_client.async_get_library_and_continue_watching = AsyncMock(
        return_value=(
            [],
            [
                {
                    "title": "Breaking Bad",
                    "type": "series",
                    "progress": 1200,
                    "duration": 3600,
                    "season": 1,
                    "episode": 1,
                    "imdb_id": "tt0903747",
                    "watched_at": NOW_ISO,
                }
            ],
        )
    )
    mock_client.async_get_series_metadata = AsyncMock(
        return_value={
            "seasons": [{"number": 1, "episodes": [{"number": 1, "title": "Pilot"}]}]
        }
    )
    coordinator = StremioDataUpdateCoordinator(
        hass=hass, client=mock_client, entry=mock_config_entry
    )

    await coordinator._async_update_data()
    data = await coordinator._async_update_data()

    mock_client.async_get_series_metadata.assert_awaited_once_with("tt0903747")
    assert data["current_watching"]["episode_title"] == "Pilot"
    assert data["resume_item"]["episode_title"] == "Pilot"


@pytest.mark.asyncio
async def test_coordinator_filters_malformed_library_and_continue_watching_items(
    hass: HomeAssistant, mock_config_entry
):
    """Test malformed API entries are filtered before downstream use."""
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    mock_client.async_get_library_and_continue_watching = AsyncMock(
        return_value=(
            [
                None,
                {
                    "title": "The Shawshank Redemption",
                    "type": "movie",
                    "imdb_id": "tt0111161",
                },
            ],
            [
                None,
                {
                    "title": "Breaking Bad",
                    "type": "series",
                    "progress": 1200,
                    "duration": 3600,
                    "season": 1,
                    "episode": 1,
                    "imdb_id": "tt0903747",
                    "watched_at": NOW_ISO,
                },
            ],
        )
    )
    mock_client.async_get_series_metadata = AsyncMock(
        return_value={
            "seasons": [
                {
                    "number": 1,
                    "episodes": [{"number": 1, "title": "Pilot"}],
                }
            ]
        }
    )

    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_client,
        entry=mock_config_entry,
    )

    data = await coordinator._async_update_data()

    assert data["library_count"] == 1
    assert len(data["library"]) == 1
    assert len(data["continue_watching"]) == 1
    assert data["current_watching"] is not None
    assert data["current_watching"]["episode_title"] == "Pilot"


# Raw datastoreGet items shaped like Stremio's real response (times in ms,
# lastWatched ISO strings, `watched` a bitfield string, state may be None).
RAW_DATASTORE_ITEMS = [
    {
        "_id": "tt1375666",
        "name": "Inception",
        "type": "movie",
        "removed": False,
        "state": {
            "lastWatched": "2024-05-01T21:00:00.000Z",
            "timeOffset": 3000000,
            "duration": 8880000,
            "timeWatched": 3000000,
            "video_id": "tt1375666",
            # Sorts above the series' bitfield: catches sorting on `watched`.
            "watched": "tt1375666:1:eJyLjgUAARUAuQ==",
        },
    },
    {
        "_id": "tt0903747",
        "name": "Breaking Bad",
        "type": "series",
        "removed": False,
        "state": {
            "lastWatched": NOW_ISO,
            "timeOffset": 1200000,
            "duration": 2700000,
            "timeWatched": 1200000,
            "video_id": "tt0903747:2:3",
            "watched": "tt0903747:2:3:5:eJyLjgUAARUAuQ==",
        },
    },
    {
        "_id": "tt0111161",
        "name": "No Last Watched",
        "type": "movie",
        "removed": False,
        "state": {"timeOffset": 600000, "duration": 8520000, "timeWatched": 600000},
    },
    {"_id": "tt0068646", "name": "No State", "type": "movie", "state": None},
    {
        "_id": "tt0133093",
        "name": "Removed",
        "type": "movie",
        "removed": True,
        "state": {
            "lastWatched": "2024-05-03T20:00:00.000Z",
            "timeOffset": 1000000,
            "duration": 8160000,
            "timeWatched": 1000000,
        },
    },
]


@pytest.mark.asyncio
async def test_coordinator_end_to_end_raw_library(
    hass: HomeAssistant, mock_config_entry
):
    """Real client processing + real coordinator selection on raw Stremio data."""
    client = StremioClient("test@example.com", "password")
    client._auth_key = "test_key"

    response = MagicMock(status=200)
    response.json = AsyncMock(return_value={"result": RAW_DATASTORE_ITEMS})
    session = MagicMock()
    session.post.return_value.__aenter__ = AsyncMock(return_value=response)
    session.post.return_value.__aexit__ = AsyncMock(return_value=False)

    coordinator = StremioDataUpdateCoordinator(
        hass=hass, client=client, entry=mock_config_entry
    )

    with patch.object(
        client, "_get_session", AsyncMock(return_value=session)
    ), patch.object(
        client, "async_get_user", AsyncMock(return_value=MOCK_USER_DATA)
    ), patch.object(
        client, "async_get_series_metadata", AsyncMock(return_value=None)
    ):
        data = await coordinator._async_update_data()

    current = data["current_watching"]
    assert current["imdb_id"] == "tt0903747"
    assert (current["season"], current["episode"]) == (2, 3)
    assert current["time_offset"] == 1200
    assert current["duration"] == 2700
    assert current["progress_percent"] == pytest.approx(44.4, abs=0.1)
    assert data["last_watched"]["imdb_id"] == "tt0903747"

    library_ids = [i["imdb_id"] for i in data["library"]]
    assert "tt0133093" not in library_ids
    assert "tt0068646" in library_ids
    assert data["library_count"] == 4
    assert [i["imdb_id"] for i in data["continue_watching"]] == [
        "tt0903747",
        "tt1375666",
        "tt0111161",
    ]


@pytest.mark.asyncio
async def test_coordinator_event_firing(hass: HomeAssistant, mock_config_entry):
    """Test that events are fired on state changes."""
    mock_client = AsyncMock()
    mock_client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    mock_client.async_get_library_and_continue_watching = AsyncMock(
        return_value=(
            MOCK_LIBRARY_ITEMS,
            [
                {
                    "title": "Test Movie",
                    "type": "movie",
                    "progress": 1800,
                    "duration": 7200,
                    "imdb_id": "tt1234567",
                    "watched_at": NOW_ISO,
                }
            ],
        )
    )

    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_client,
        entry=mock_config_entry,
    )

    # First update - no previous state, so playback started event
    await coordinator._async_update_data()

    # Events should be fired on hass.bus


@pytest.mark.asyncio
async def test_coordinator_cache_behavior(
    hass: HomeAssistant, mock_config_entry, mock_stremio_client_for_coordinator
):
    """Test that coordinator caches data appropriately."""
    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_stremio_client_for_coordinator,
        entry=mock_config_entry,
    )

    # First fetch
    data1 = await coordinator._async_update_data()

    # Second fetch
    data2 = await coordinator._async_update_data()

    # Verify data consistency
    assert data1.get("library") == data2.get("library")


@pytest.mark.asyncio
async def test_coordinator_partial_failure(hass: HomeAssistant, mock_config_entry):
    """Test handling of partial API failures."""
    mock_client = AsyncMock()
    # User succeeds
    mock_client.async_get_user = AsyncMock(return_value=MOCK_USER_DATA)
    # Library fetch fails
    mock_client.async_get_library_and_continue_watching = AsyncMock(
        side_effect=Exception("API Error")
    )

    coordinator = StremioDataUpdateCoordinator(
        hass=hass,
        client=mock_client,
        entry=mock_config_entry,
    )

    # Should raise UpdateFailed due to unexpected error
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()
