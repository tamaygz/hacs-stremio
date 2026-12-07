"""Tests for Stremio services."""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.stremio.const import (
    DOMAIN,
    EVENT_PLAYBACK_STARTED,
    SERVICE_SEARCH_LIBRARY,
    SERVICE_GET_STREAMS,
    SERVICE_ADD_TO_LIBRARY,
    SERVICE_REMOVE_FROM_LIBRARY,
    SERVICE_REFRESH_LIBRARY,
    SERVICE_HANDOVER_TO_APPLE_TV,
    SERVICE_GET_UPCOMING_EPISODES,
    SERVICE_GET_RECOMMENDATIONS,
    SERVICE_GET_SIMILAR_CONTENT,
    SERVICE_SET_CURRENTLY_WATCHING,
    SERVICE_MARK_WATCHED,
    SERVICE_UPDATE_WATCH_PROGRESS,
    CONF_APPLE_TV_ENTITY_ID,
)
from custom_components.stremio.services import (
    async_setup_services,
    async_unload_services,
)

from .conftest import MOCK_LIBRARY_ITEMS, MOCK_STREAMS


@pytest.fixture
def mock_service_hass(hass: HomeAssistant, mock_coordinator):
    """Set up mock hass with coordinator for services."""
    mock_client = AsyncMock()
    mock_client.async_get_streams = AsyncMock(return_value=MOCK_STREAMS)
    mock_client.async_add_to_library = AsyncMock(return_value=True)
    mock_client.async_remove_from_library = AsyncMock(return_value=True)
    mock_client.async_get_upcoming_episodes = AsyncMock(
        return_value=[
            {
                "series_id": "tt0903747",
                "series_title": "Breaking Bad",
                "season": 5,
                "episode": 10,
                "episode_title": "Buried",
                "air_date": "2024-01-15T00:00:00Z",
                "air_date_formatted": "2024-01-15",
                "days_until": 3,
            }
        ]
    )
    mock_client.async_get_recommendations = AsyncMock(
        return_value=[
            {
                "id": "tt1234567",
                "title": "Recommended Movie",
                "type": "movie",
                "recommendation_reason": "Based on your interest in Drama",
            }
        ]
    )
    mock_client.async_get_similar_content = AsyncMock(
        return_value=[
            {
                "id": "tt7654321",
                "title": "Similar Show",
                "type": "series",
                "similarity_reason": "Similar Drama content",
            }
        ]
    )

    hass.data[DOMAIN] = {
        "test_entry": {
            "coordinator": mock_coordinator,
            "client": mock_client,
        }
    }

    return hass


class TestSearchLibraryService:
    """Tests for the search_library service."""

    @pytest.mark.asyncio
    async def test_search_by_title(self, mock_service_hass, mock_coordinator):
        """Test searching library by title."""
        mock_coordinator.data = {"library": MOCK_LIBRARY_ITEMS}

        await async_setup_services(mock_service_hass)

        # Call the service
        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_SEARCH_LIBRARY,
            {"query": "Shawshank", "search_type": "title", "limit": 10},
            blocking=True,
            return_response=True,
        )

        assert "results" in result
        assert "count" in result

    @pytest.mark.asyncio
    async def test_search_empty_query(self, mock_service_hass, mock_coordinator):
        """Test searching with empty query."""
        mock_coordinator.data = {"library": MOCK_LIBRARY_ITEMS}

        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_SEARCH_LIBRARY,
            {"query": "", "search_type": "all", "limit": 10},
            blocking=True,
            return_response=True,
        )

        # Should return empty results
        assert result["count"] == 0


class TestGetStreamsService:
    """Tests for the get_streams service."""

    @pytest.mark.asyncio
    async def test_get_stream_url_success(self, mock_service_hass, mock_coordinator):
        """Test getting stream URL successfully."""
        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_GET_STREAMS,
            {
                "media_id": "tt0111161",
                "media_type": "movie",
            },
            blocking=True,
            return_response=True,
        )

        assert "streams" in result
        assert "count" in result

    @pytest.mark.asyncio
    async def test_get_stream_url_series(self, mock_service_hass, mock_coordinator):
        """Test getting stream URL for series episode."""
        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_GET_STREAMS,
            {
                "media_id": "tt0903747",
                "media_type": "series",
                "season": 1,
                "episode": 1,
            },
            blocking=True,
            return_response=True,
        )

        assert "streams" in result

    @pytest.mark.asyncio
    async def test_get_stream_url_series_missing_episode(
        self, mock_service_hass, mock_coordinator
    ):
        """Test validation error when series missing season/episode."""
        await async_setup_services(mock_service_hass)

        with pytest.raises(ServiceValidationError):
            await mock_service_hass.services.async_call(
                DOMAIN,
                SERVICE_GET_STREAMS,
                {
                    "media_id": "tt0903747",
                    "media_type": "series",
                    # Missing season and episode
                },
                blocking=True,
                return_response=True,
            )


class TestAddToLibraryService:
    """Tests for the add_to_library service."""

    @pytest.mark.asyncio
    async def test_add_to_library(self, mock_service_hass, mock_coordinator):
        """Test adding item to library."""
        await async_setup_services(mock_service_hass)

        # Call the service without response since it doesn't support responses
        await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_ADD_TO_LIBRARY,
            {
                "media_id": "tt1234567",
                "media_type": "movie",
            },
            blocking=True,
        )

        # Verify client method was called
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_add_to_library.assert_called_once()

        # Verify refresh was requested
        mock_coordinator.async_request_refresh.assert_called()

    @pytest.mark.asyncio
    async def test_add_to_library_with_config_entry_id(
        self, mock_service_hass, mock_coordinator
    ):
        """Test add_to_library targets the specified config entry."""
        primary_client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        second_coordinator = MagicMock()
        second_coordinator.async_request_refresh = AsyncMock()
        second_client = AsyncMock()
        mock_service_hass.data[DOMAIN]["second_entry"] = {
            "coordinator": second_coordinator,
            "client": second_client,
        }

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_ADD_TO_LIBRARY,
            {
                "media_id": "tt1234567",
                "media_type": "movie",
                "config_entry_id": "second_entry",
            },
            blocking=True,
        )

        second_client.async_add_to_library.assert_called_once_with(
            "tt1234567", "movie"
        )
        second_coordinator.async_request_refresh.assert_called_once()
        primary_client.async_add_to_library.assert_not_called()


class TestRemoveFromLibraryService:
    """Tests for the remove_from_library service."""

    @pytest.mark.asyncio
    async def test_remove_from_library(self, mock_service_hass, mock_coordinator):
        """Test removing item from library."""
        await async_setup_services(mock_service_hass)

        # Call the service without response since it doesn't support responses
        await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_REMOVE_FROM_LIBRARY,
            {
                "media_id": "tt0111161",
            },
            blocking=True,
        )

        # Verify client method was called
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_remove_from_library.assert_called_once()

        # Verify refresh was requested
        mock_coordinator.async_request_refresh.assert_called()


class TestRefreshLibraryService:
    """Tests for the refresh_library service."""

    @pytest.mark.asyncio
    async def test_refresh_library(self, mock_service_hass, mock_coordinator):
        """Test refreshing library."""
        await async_setup_services(mock_service_hass)

        # Call the service without response since it doesn't support responses
        await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_REFRESH_LIBRARY,
            {},
            blocking=True,
        )

        mock_coordinator.async_request_refresh.assert_called()


class TestHandoverService:
    """Tests for the Apple TV handover service."""

    @pytest.mark.asyncio
    async def test_handover_with_stream_url(self, mock_service_hass, mock_coordinator):
        """Test handover with provided stream URL."""
        mock_coordinator.data = {"current_watching": None}

        mock_service_hass.states.async_set("media_player.apple_tv", "idle")
        await async_setup_services(mock_service_hass)

        with patch(
            "custom_components.stremio.playback_helpers.HandoverManager"
        ) as mock_handover:
            mock_manager = MagicMock()
            mock_manager.handover = AsyncMock(return_value={"success": True})
            mock_handover.return_value = mock_manager

            # Call the service without response since it doesn't support responses
            await mock_service_hass.services.async_call(
                DOMAIN,
                SERVICE_HANDOVER_TO_APPLE_TV,
                {
                    "device_id": "media_player.apple_tv",
                    "stream_url": "http://example.com/stream.mp4",
                    "method": "vlc",
                },
                blocking=True,
            )

            mock_manager.handover.assert_called_once()

    @pytest.mark.asyncio
    async def test_handover_fires_no_playback_event(
        self, mock_service_hass, mock_coordinator
    ):
        """The service must not fire playback_started itself (leaks stream_url)."""
        mock_coordinator.data = {"current_watching": None}
        events = []
        mock_service_hass.bus.async_listen(EVENT_PLAYBACK_STARTED, events.append)

        mock_service_hass.states.async_set("media_player.apple_tv", "idle")
        await async_setup_services(mock_service_hass)

        with patch(
            "custom_components.stremio.playback_helpers.HandoverManager"
        ) as mock_handover:
            mock_manager = MagicMock()
            mock_manager.handover = AsyncMock(return_value={"success": True})
            mock_handover.return_value = mock_manager

            await mock_service_hass.services.async_call(
                DOMAIN,
                SERVICE_HANDOVER_TO_APPLE_TV,
                {
                    "device_id": "media_player.apple_tv",
                    "stream_url": "https://debrid.example/apikey123/stream.mp4",
                },
                blocking=True,
            )
            await mock_service_hass.async_block_till_done()

        mock_manager.handover.assert_called_once()
        assert events == []

    @pytest.mark.asyncio
    async def test_handover_series_media_id(self, mock_service_hass, mock_coordinator):
        """Test handover with a series media_id fetches series streams."""
        mock_service_hass.states.async_set("media_player.apple_tv", "idle")
        await async_setup_services(mock_service_hass)
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]

        with patch(
            "custom_components.stremio.playback_helpers.HandoverManager"
        ) as mock_handover:
            mock_manager = MagicMock()
            mock_manager.handover = AsyncMock(return_value={"success": True})
            mock_handover.return_value = mock_manager

            await mock_service_hass.services.async_call(
                DOMAIN,
                SERVICE_HANDOVER_TO_APPLE_TV,
                {
                    "device_id": "media_player.apple_tv",
                    "media_id": "tt0903747",
                    "media_type": "series",
                    "season": 2,
                    "episode": 3,
                },
                blocking=True,
            )

            client.async_get_streams.assert_called_once_with(
                media_id="tt0903747", media_type="series", season=2, episode=3
            )
            mock_manager.handover.assert_called_once()


class TestHandoverTargetResolution:
    """device_id is optional: the integration options supply the target."""

    @staticmethod
    async def _call_handover(hass, data):
        with patch(
            "custom_components.stremio.playback_helpers.HandoverManager"
        ) as mock_handover:
            mock_manager = MagicMock()
            mock_manager.handover = AsyncMock(return_value={"success": True})
            mock_handover.return_value = mock_manager
            await hass.services.async_call(
                DOMAIN, SERVICE_HANDOVER_TO_APPLE_TV, data, blocking=True
            )
            return mock_manager

    @staticmethod
    def _add_configured_entity(hass, entity_id):
        from pytest_homeassistant_custom_component.common import MockConfigEntry

        MockConfigEntry(
            domain=DOMAIN,
            entry_id="test_entry",
            options={CONF_APPLE_TV_ENTITY_ID: entity_id},
        ).add_to_hass(hass)

    @pytest.mark.asyncio
    async def test_requested_entity_used_when_present(
        self, mock_service_hass, mock_coordinator
    ):
        """A requested media_player is used as the target."""
        mock_coordinator.data = {"current_watching": None}
        mock_service_hass.states.async_set("media_player.living_room", "idle")
        await async_setup_services(mock_service_hass)

        manager = await self._call_handover(
            mock_service_hass,
            {
                "device_id": "media_player.living_room",
                "stream_url": "https://example.com/a.mkv",
                "method": "vlc",
            },
        )

        assert manager.handover.call_args.kwargs["device_identifier"] == (
            "media_player.living_room"
        )

    @pytest.mark.asyncio
    async def test_missing_explicit_device_raises(
        self, mock_service_hass, mock_coordinator
    ):
        """A device_id that doesn't exist is an error, not a fallback to another TV."""
        mock_coordinator.data = {"current_watching": None}
        mock_service_hass.states.async_set("media_player.bedroom", "idle")
        self._add_configured_entity(mock_service_hass, "media_player.bedroom")
        await async_setup_services(mock_service_hass)

        with pytest.raises(ServiceValidationError) as err:
            await self._call_handover(
                mock_service_hass,
                {
                    "device_id": "media_player.bedroom_atv",
                    "stream_url": "https://example.com/a.mkv",
                    "method": "vlc",
                },
            )

        assert err.value.translation_key == "apple_tv_entity_not_found"
        assert err.value.translation_placeholders == {
            "entity_id": "media_player.bedroom_atv"
        }

    @pytest.mark.asyncio
    async def test_omitted_device_uses_configured(
        self, mock_service_hass, mock_coordinator
    ):
        """An omitted device_id uses the configured default."""
        mock_coordinator.data = {"current_watching": None}
        mock_service_hass.states.async_set("media_player.bedroom", "idle")
        self._add_configured_entity(mock_service_hass, "media_player.bedroom")
        await async_setup_services(mock_service_hass)

        manager = await self._call_handover(
            mock_service_hass,
            {"stream_url": "https://example.com/a.mkv", "method": "vlc"},
        )

        assert manager.handover.call_args.kwargs["device_identifier"] == (
            "media_player.bedroom"
        )


    @pytest.mark.asyncio
    async def test_wake_delay_passed_to_handover(
        self, mock_service_hass, mock_coordinator
    ):
        """wake_delay from the service call reaches the handover manager."""
        mock_coordinator.data = {"current_watching": None}
        mock_service_hass.states.async_set("media_player.living_room", "idle")
        await async_setup_services(mock_service_hass)

        manager = await self._call_handover(
            mock_service_hass,
            {
                "device_id": "media_player.living_room",
                "stream_url": "https://example.com/a.mkv",
                "method": "vlc",
                "wake_delay": 25,
            },
        )

        assert manager.handover.call_args.kwargs["wake_delay"] == 25


class TestHandoverProgressTracking:
    """A VLC handover with a media_id saves VLC's progress to Stremio."""

    @staticmethod
    async def _handover(hass, data, method="vlc"):
        with (
            patch(
                "custom_components.stremio.playback_helpers.HandoverManager"
            ) as mock_handover,
            patch(
                "custom_components.stremio.playback_helpers.async_start_tracking"
            ) as start,
        ):
            mock_manager = MagicMock()
            mock_manager.handover = AsyncMock(
                return_value={
                    "success": True,
                    "method": method,
                    "entity_id": "media_player.living_room",
                }
            )
            mock_handover.return_value = mock_manager
            hass.states.async_set("media_player.living_room", "idle")
            await hass.services.async_call(
                DOMAIN, SERVICE_HANDOVER_TO_APPLE_TV, data, blocking=True
            )
            return start

    @pytest.mark.asyncio
    async def test_vlc_handover_starts_tracking(
        self, mock_service_hass, mock_coordinator
    ):
        mock_coordinator.data = {"current_watching": None}
        await async_setup_services(mock_service_hass)

        start = await self._handover(
            mock_service_hass,
            {
                "device_id": "media_player.living_room",
                "stream_url": "https://example.com/a.mkv",
                "media_id": "tt0903747",
                "media_type": "series",
                "season": 2,
                "episode": 3,
            },
        )

        start.assert_called_once()
        media = start.call_args.args[3]
        assert (media.media_id, media.season, media.episode) == ("tt0903747", 2, 3)

    @pytest.mark.asyncio
    async def test_title_and_poster_shown_as_now_playing(
        self, mock_service_hass, mock_coordinator
    ):
        mock_coordinator.data = {"current_watching": None}
        await async_setup_services(mock_service_hass)

        await self._handover(
            mock_service_hass,
            {
                "device_id": "media_player.living_room",
                "stream_url": "https://example.com/a.mkv",
                "media_id": "tt1",
                "title": "Film",
                "poster": "https://img.example/p.jpg",
            },
        )

        media_info = mock_coordinator.set_current_media.call_args.args[0]
        assert media_info["title"] == "Film"
        assert media_info["poster"] == "https://img.example/p.jpg"

    @pytest.mark.asyncio
    async def test_track_progress_off(self, mock_service_hass, mock_coordinator):
        mock_coordinator.data = {"current_watching": None}
        await async_setup_services(mock_service_hass)

        start = await self._handover(
            mock_service_hass,
            {
                "device_id": "media_player.living_room",
                "stream_url": "https://example.com/a.mkv",
                "media_id": "tt1",
                "track_progress": False,
            },
        )

        start.assert_not_called()

    @pytest.mark.asyncio
    async def test_airplay_handover_not_tracked(
        self, mock_service_hass, mock_coordinator
    ):
        mock_coordinator.data = {"current_watching": None}
        await async_setup_services(mock_service_hass)

        start = await self._handover(
            mock_service_hass,
            {
                "device_id": "media_player.living_room",
                "stream_url": "https://example.com/a.m3u8",
                "media_id": "tt1",
            },
            method="airplay",
        )

        start.assert_not_called()


class TestServiceRegistration:
    """Tests for service registration."""

    @pytest.mark.asyncio
    async def test_services_registered(
        self, hass: HomeAssistant, mock_config_entry, mock_coordinator
    ):
        """Test that all services are registered on setup."""
        mock_client = AsyncMock()
        hass.data[DOMAIN] = {
            mock_config_entry.entry_id: {
                "coordinator": mock_coordinator,
                "client": mock_client,
            }
        }

        await async_setup_services(hass)

        # Verify services were registered
        assert hass.services.has_service(DOMAIN, SERVICE_SEARCH_LIBRARY)
        assert hass.services.has_service(DOMAIN, SERVICE_GET_STREAMS)
        assert hass.services.has_service(DOMAIN, SERVICE_ADD_TO_LIBRARY)
        assert hass.services.has_service(DOMAIN, SERVICE_REMOVE_FROM_LIBRARY)
        assert hass.services.has_service(DOMAIN, SERVICE_REFRESH_LIBRARY)
        assert hass.services.has_service(DOMAIN, SERVICE_HANDOVER_TO_APPLE_TV)
        assert hass.services.has_service(DOMAIN, SERVICE_GET_UPCOMING_EPISODES)
        assert hass.services.has_service(DOMAIN, SERVICE_GET_RECOMMENDATIONS)
        assert hass.services.has_service(DOMAIN, SERVICE_GET_SIMILAR_CONTENT)
        assert hass.services.has_service(DOMAIN, SERVICE_SET_CURRENTLY_WATCHING)
        assert hass.services.has_service(DOMAIN, SERVICE_UPDATE_WATCH_PROGRESS)
        assert hass.services.has_service(DOMAIN, SERVICE_MARK_WATCHED)

    @pytest.mark.asyncio
    async def test_services_unregistered(self, hass: HomeAssistant):
        """Test that all services are unregistered on unload."""
        # First setup services
        hass.data[DOMAIN] = {
            "test_entry": {"coordinator": MagicMock(), "client": AsyncMock()}
        }
        await async_setup_services(hass)

        # Then unload
        await async_unload_services(hass)

        # Verify services were removed
        assert not hass.services.has_service(DOMAIN, SERVICE_SEARCH_LIBRARY)
        assert not hass.services.has_service(DOMAIN, SERVICE_GET_STREAMS)


class TestGetUpcomingEpisodesService:
    """Tests for the get_upcoming_episodes service."""

    @pytest.mark.asyncio
    async def test_get_upcoming_episodes(self, mock_service_hass, mock_coordinator):
        """Test getting upcoming episodes."""
        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_GET_UPCOMING_EPISODES,
            {"days_ahead": 7},
            blocking=True,
            return_response=True,
        )

        assert "episodes" in result
        assert "count" in result
        assert "days_ahead" in result

        # Verify client method was called
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_get_upcoming_episodes.assert_called_once_with(days_ahead=7)

    @pytest.mark.asyncio
    async def test_get_upcoming_episodes_default_days(
        self, mock_service_hass, mock_coordinator
    ):
        """Test getting upcoming episodes with default days_ahead."""
        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_GET_UPCOMING_EPISODES,
            {},
            blocking=True,
            return_response=True,
        )

        assert "episodes" in result
        # Verify default value of 7 was used
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_get_upcoming_episodes.assert_called_once_with(days_ahead=7)


class TestGetRecommendationsService:
    """Tests for the get_recommendations service."""

    @pytest.mark.asyncio
    async def test_get_recommendations_all(self, mock_service_hass, mock_coordinator):
        """Test getting all recommendations."""
        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_GET_RECOMMENDATIONS,
            {"limit": 20},
            blocking=True,
            return_response=True,
        )

        assert "recommendations" in result
        assert "count" in result

        # Verify client method was called
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_get_recommendations.assert_called_once_with(
            media_type=None,
            limit=20,
        )

    @pytest.mark.asyncio
    async def test_get_recommendations_movies_only(
        self, mock_service_hass, mock_coordinator
    ):
        """Test getting movie recommendations only."""
        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_GET_RECOMMENDATIONS,
            {"media_type": "movie", "limit": 10},
            blocking=True,
            return_response=True,
        )

        assert "recommendations" in result
        assert "media_type" in result

        # Verify client method was called with movie type
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_get_recommendations.assert_called_once_with(
            media_type="movie",
            limit=10,
        )

    @pytest.mark.asyncio
    async def test_get_recommendations_series_only(
        self, mock_service_hass, mock_coordinator
    ):
        """Test getting series recommendations only."""
        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_GET_RECOMMENDATIONS,
            {"media_type": "series", "limit": 15},
            blocking=True,
            return_response=True,
        )

        assert "recommendations" in result

        # Verify client method was called with series type
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_get_recommendations.assert_called_once_with(
            media_type="series",
            limit=15,
        )


class TestGetSimilarContentService:
    """Tests for the get_similar_content service."""

    @pytest.mark.asyncio
    async def test_get_similar_content(self, mock_service_hass, mock_coordinator):
        """Test getting similar content."""
        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_GET_SIMILAR_CONTENT,
            {"media_id": "tt0903747", "limit": 10},
            blocking=True,
            return_response=True,
        )

        assert "similar" in result
        assert "count" in result
        assert "source_media_id" in result

        # Verify client method was called
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_get_similar_content.assert_called_once_with(
            media_id="tt0903747",
            limit=10,
        )

    @pytest.mark.asyncio
    async def test_get_similar_content_default_limit(
        self, mock_service_hass, mock_coordinator
    ):
        """Test getting similar content with default limit."""
        await async_setup_services(mock_service_hass)

        result = await mock_service_hass.services.async_call(
            DOMAIN,
            SERVICE_GET_SIMILAR_CONTENT,
            {"media_id": "tt0468569"},
            blocking=True,
            return_response=True,
        )

        assert "similar" in result

        # Verify default limit of 10 was used
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_get_similar_content.assert_called_once_with(
            media_id="tt0468569",
            limit=10,
        )


class TestSetCurrentlyWatchingService:
    """Tests for the set_currently_watching service."""

    @pytest.mark.asyncio
    async def test_set_currently_watching_movie(self, mock_service_hass, mock_coordinator):
        """Test setting a movie as currently watching."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_set_currently_watching = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "set_currently_watching",
            {
                "media_id": "tt0111161",
                "media_type": "movie",
                "progress": 300,
                "duration": 7200,
            },
            blocking=True,
        )

        client.async_set_currently_watching.assert_called_once_with(
            media_id="tt0111161",
            media_type="movie",
            season=None,
            episode=None,
            progress=300,
            duration=7200,
        )

    @pytest.mark.asyncio
    async def test_set_currently_watching_series(self, mock_service_hass, mock_coordinator):
        """Test setting a series episode as currently watching."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_set_currently_watching = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "set_currently_watching",
            {
                "media_id": "tt0903747",
                "media_type": "series",
                "season": 1,
                "episode": 1,
                "progress": 120,
                "duration": 3600,
            },
            blocking=True,
        )

        client.async_set_currently_watching.assert_called_once_with(
            media_id="tt0903747",
            media_type="series",
            season=1,
            episode=1,
            progress=120,
            duration=3600,
        )

    @pytest.mark.asyncio
    async def test_set_currently_watching_with_config_entry_id(
        self, mock_service_hass, mock_coordinator
    ):
        """Test set_currently_watching targets the specified config entry."""
        primary_client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        primary_client.async_set_currently_watching = AsyncMock(return_value=True)

        second_coordinator = MagicMock()
        second_coordinator.async_request_refresh = AsyncMock()
        second_client = AsyncMock()
        second_client.async_set_currently_watching = AsyncMock(return_value=True)
        mock_service_hass.data[DOMAIN]["second_entry"] = {
            "coordinator": second_coordinator,
            "client": second_client,
        }

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "set_currently_watching",
            {
                "media_id": "tt0111161",
                "media_type": "movie",
                "config_entry_id": "second_entry",
            },
            blocking=True,
        )

        second_client.async_set_currently_watching.assert_called_once()
        primary_client.async_set_currently_watching.assert_not_called()

    @pytest.mark.asyncio
    async def test_set_currently_watching_series_missing_season_episode(
        self, mock_service_hass, mock_coordinator
    ):
        """Test validation error when series is missing season/episode."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_set_currently_watching = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        with pytest.raises(ServiceValidationError):
            await mock_service_hass.services.async_call(
                DOMAIN,
                "set_currently_watching",
                {
                    "media_id": "tt0903747",
                    "media_type": "series",
                    # Missing season and episode
                },
                blocking=True,
            )

    @pytest.mark.asyncio
    async def test_set_currently_watching_fallback_to_watched(
        self, mock_service_hass, mock_coordinator
    ):
        """Test fallback_to_watched when set_currently_watching fails."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_set_currently_watching = AsyncMock(return_value=False)
        client.async_mark_watched = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "set_currently_watching",
            {
                "media_id": "tt0111161",
                "media_type": "movie",
                "fallback_to_watched": True,
            },
            blocking=True,
        )

        client.async_set_currently_watching.assert_called_once()
        client.async_mark_watched.assert_called_once()

    @pytest.mark.asyncio
    async def test_set_currently_watching_failure_raises_error(
        self, mock_service_hass, mock_coordinator
    ):
        """Test that HomeAssistantError is raised when set_currently_watching fails without fallback."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_set_currently_watching = AsyncMock(return_value=False)

        await async_setup_services(mock_service_hass)

        with pytest.raises(HomeAssistantError):
            await mock_service_hass.services.async_call(
                DOMAIN,
                "set_currently_watching",
                {
                    "media_id": "tt0111161",
                    "media_type": "movie",
                    "fallback_to_watched": False,
                },
                blocking=True,
            )


class TestUpdateWatchProgressService:
    """Tests for the update_watch_progress service."""

    @pytest.mark.asyncio
    async def test_update_watch_progress_movie(self, mock_service_hass, mock_coordinator):
        """Test updating watch progress for a movie."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_update_watch_progress = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "update_watch_progress",
            {
                "media_id": "tt0111161",
                "media_type": "movie",
                "progress": 600,
                "duration": 7200,
            },
            blocking=True,
        )

        client.async_update_watch_progress.assert_called_once_with(
            media_id="tt0111161",
            media_type="movie",
            season=None,
            episode=None,
            progress=600,
            duration=7200,
        )

    @pytest.mark.asyncio
    async def test_update_watch_progress_series(self, mock_service_hass, mock_coordinator):
        """Test updating watch progress for a series episode."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_update_watch_progress = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "update_watch_progress",
            {
                "media_id": "tt0903747",
                "media_type": "series",
                "season": 2,
                "episode": 5,
                "progress": 900,
            },
            blocking=True,
        )

        client.async_update_watch_progress.assert_called_once_with(
            media_id="tt0903747",
            media_type="series",
            season=2,
            episode=5,
            progress=900,
            duration=None,
        )

    @pytest.mark.asyncio
    async def test_update_watch_progress_with_config_entry_id(
        self, mock_service_hass, mock_coordinator
    ):
        """Test update_watch_progress targets the specified config entry."""
        primary_client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        primary_client.async_update_watch_progress = AsyncMock(return_value=True)

        second_coordinator = MagicMock()
        second_coordinator.async_request_refresh = AsyncMock()
        second_client = AsyncMock()
        second_client.async_update_watch_progress = AsyncMock(return_value=True)
        mock_service_hass.data[DOMAIN]["second_entry"] = {
            "coordinator": second_coordinator,
            "client": second_client,
        }

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "update_watch_progress",
            {
                "media_id": "tt0111161",
                "media_type": "movie",
                "progress": 600,
                "config_entry_id": "second_entry",
            },
            blocking=True,
        )

        second_client.async_update_watch_progress.assert_called_once()
        primary_client.async_update_watch_progress.assert_not_called()

    @pytest.mark.asyncio
    async def test_update_watch_progress_series_missing_season_episode(
        self, mock_service_hass, mock_coordinator
    ):
        """Test validation error when series is missing season/episode."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_update_watch_progress = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        with pytest.raises(ServiceValidationError):
            await mock_service_hass.services.async_call(
                DOMAIN,
                "update_watch_progress",
                {
                    "media_id": "tt0903747",
                    "media_type": "series",
                    "progress": 900,
                    # Missing season and episode
                },
                blocking=True,
            )

    @pytest.mark.asyncio
    async def test_update_watch_progress_failure_raises_error(
        self, mock_service_hass, mock_coordinator
    ):
        """Test that HomeAssistantError is raised when update_watch_progress fails."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_update_watch_progress = AsyncMock(return_value=False)

        await async_setup_services(mock_service_hass)

        with pytest.raises(HomeAssistantError):
            await mock_service_hass.services.async_call(
                DOMAIN,
                "update_watch_progress",
                {
                    "media_id": "tt0111161",
                    "media_type": "movie",
                    "progress": 600,
                },
                blocking=True,
            )


class TestMarkWatchedService:
    """Tests for the mark_watched service."""

    @pytest.mark.asyncio
    async def test_mark_watched_movie(self, mock_service_hass, mock_coordinator):
        """Test marking a movie as watched."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_mark_watched = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "mark_watched",
            {
                "media_id": "tt0111161",
                "media_type": "movie",
            },
            blocking=True,
        )

        client.async_mark_watched.assert_called_once_with(
            media_id="tt0111161",
            media_type="movie",
            season=None,
            episode=None,
            progress=None,
            duration=None,
        )

    @pytest.mark.asyncio
    async def test_mark_watched_series_episode(self, mock_service_hass, mock_coordinator):
        """Test marking a series episode as watched."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_mark_watched = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "mark_watched",
            {
                "media_id": "tt0903747",
                "media_type": "series",
                "season": 3,
                "episode": 7,
            },
            blocking=True,
        )

        client.async_mark_watched.assert_called_once_with(
            media_id="tt0903747",
            media_type="series",
            season=3,
            episode=7,
            progress=None,
            duration=None,
        )

    @pytest.mark.asyncio
    async def test_mark_watched_with_config_entry_id(
        self, mock_service_hass, mock_coordinator
    ):
        """Test mark_watched targets the specified config entry."""
        primary_client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        primary_client.async_mark_watched = AsyncMock(return_value=True)

        second_coordinator = MagicMock()
        second_coordinator.async_request_refresh = AsyncMock()
        second_client = AsyncMock()
        second_client.async_mark_watched = AsyncMock(return_value=True)
        mock_service_hass.data[DOMAIN]["second_entry"] = {
            "coordinator": second_coordinator,
            "client": second_client,
        }

        await async_setup_services(mock_service_hass)

        await mock_service_hass.services.async_call(
            DOMAIN,
            "mark_watched",
            {
                "media_id": "tt0111161",
                "media_type": "movie",
                "config_entry_id": "second_entry",
            },
            blocking=True,
        )

        second_client.async_mark_watched.assert_called_once()
        primary_client.async_mark_watched.assert_not_called()

    @pytest.mark.asyncio
    async def test_mark_watched_series_missing_season_episode(
        self, mock_service_hass, mock_coordinator
    ):
        """Test validation error when series is missing season/episode."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_mark_watched = AsyncMock(return_value=True)

        await async_setup_services(mock_service_hass)

        with pytest.raises(ServiceValidationError):
            await mock_service_hass.services.async_call(
                DOMAIN,
                "mark_watched",
                {
                    "media_id": "tt0903747",
                    "media_type": "series",
                    # Missing season and episode
                },
                blocking=True,
            )

    @pytest.mark.asyncio
    async def test_mark_watched_failure_raises_error(
        self, mock_service_hass, mock_coordinator
    ):
        """Test that HomeAssistantError is raised when mark_watched fails."""
        client = mock_service_hass.data[DOMAIN]["test_entry"]["client"]
        client.async_mark_watched = AsyncMock(return_value=False)

        await async_setup_services(mock_service_hass)

        with pytest.raises(HomeAssistantError):
            await mock_service_hass.services.async_call(
                DOMAIN,
                "mark_watched",
                {
                    "media_id": "tt0111161",
                    "media_type": "movie",
                },
                blocking=True,
            )
