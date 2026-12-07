"""Tests for Stremio API client streaming features."""

from __future__ import annotations

import asyncio

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.stremio.stremio_client import StremioClient


class TestAddonSorting:
    """Tests for addon sorting by user preference."""

    def test_sort_addons_by_preference_basic(self):
        """Test basic addon sorting by preference list."""
        client = StremioClient("test@example.com", "password")

        addons = [
            {"name": "CinemetaStreams", "id": "cinemeta"},
            {"name": "Torrentio", "id": "torrentio"},
            {"name": "OpenSubtitles", "id": "opensubtitles"},
        ]

        addon_order = ["Torrentio", "OpenSubtitles", "CinemetaStreams"]

        result = client._sort_addons_by_preference(addons, addon_order)

        assert result[0]["name"] == "Torrentio"
        assert result[1]["name"] == "OpenSubtitles"
        assert result[2]["name"] == "CinemetaStreams"

    def test_sort_addons_by_preference_partial(self):
        """Test sorting when only some addons are in preference list."""
        client = StremioClient("test@example.com", "password")

        addons = [
            {"name": "Addon1", "id": "addon1"},
            {"name": "Addon2", "id": "addon2"},
            {"name": "Addon3", "id": "addon3"},
        ]

        # Only specify order for Addon2
        addon_order = ["Addon2"]

        result = client._sort_addons_by_preference(addons, addon_order)

        # Addon2 should be first, others follow
        assert result[0]["name"] == "Addon2"

    def test_sort_addons_by_preference_empty_order(self):
        """Test sorting with empty preference list."""
        client = StremioClient("test@example.com", "password")

        addons = [
            {"name": "Addon1", "id": "addon1"},
            {"name": "Addon2", "id": "addon2"},
        ]

        result = client._sort_addons_by_preference(addons, [])

        # Should return addons unchanged
        assert len(result) == 2

    def test_sort_addons_by_preference_string_parsing(self):
        """Test sorting when addon_order is a multiline string."""
        client = StremioClient("test@example.com", "password")

        addons = [
            {"name": "CinemetaStreams", "id": "cinemeta"},
            {"name": "Torrentio", "id": "torrentio"},
        ]

        # Multiline string as it comes from config
        addon_order = "Torrentio\nCinemetaStreams"

        result = client._sort_addons_by_preference(addons, addon_order)

        assert result[0]["name"] == "Torrentio"
        assert result[1]["name"] == "CinemetaStreams"

    def test_sort_addons_case_insensitive(self):
        """Test that sorting is case insensitive."""
        client = StremioClient("test@example.com", "password")

        addons = [
            {"name": "TORRENTIO", "id": "torrentio"},
            {"name": "CinemetaStreams", "id": "cinemeta"},
        ]

        addon_order = ["torrentio", "cinemetastreams"]

        result = client._sort_addons_by_preference(addons, addon_order)

        assert result[0]["name"] == "TORRENTIO"
        assert result[1]["name"] == "CinemetaStreams"

    def test_sort_addons_by_id(self):
        """Test sorting by addon ID when name doesn't match."""
        client = StremioClient("test@example.com", "password")

        addons = [
            {"name": "Some Addon Name", "id": "torrentio"},
            {"name": "Another Addon", "id": "cinemeta"},
        ]

        # Use addon IDs in preference
        addon_order = ["cinemeta", "torrentio"]

        result = client._sort_addons_by_preference(addons, addon_order)

        assert result[0]["id"] == "cinemeta"
        assert result[1]["id"] == "torrentio"


class TestQualityFiltering:
    """Tests for stream quality filtering."""

    def test_filter_streams_4k(self):
        """Test filtering for 4K streams."""
        client = StremioClient("test@example.com", "password")

        streams = [
            {"name": "Source1", "title": "1080p BluRay"},
            {"name": "Source2", "title": "4K HDR"},
            {"name": "Source3", "title": "2160p UHD"},
            {"name": "Source4", "title": "720p WEB"},
        ]

        result = client._filter_streams_by_quality(streams, "4k")

        # 4K and 2160p should be first
        assert len(result) == 4
        assert result[0]["title"] == "4K HDR"
        assert result[1]["title"] == "2160p UHD"

    def test_filter_streams_1080p(self):
        """Test filtering for 1080p streams."""
        client = StremioClient("test@example.com", "password")

        streams = [
            {"name": "Source1", "title": "720p WEB"},
            {"name": "Source2", "title": "1080p BluRay"},
            {"name": "Source3", "title": "Full HD Movie"},
            {"name": "Source4", "title": "480p HDTV"},
        ]

        result = client._filter_streams_by_quality(streams, "1080p")

        # 1080p and FHD should be first
        assert result[0]["title"] == "1080p BluRay"
        assert result[1]["title"] == "Full HD Movie"

    def test_filter_streams_720p(self):
        """Test filtering for 720p streams."""
        client = StremioClient("test@example.com", "password")

        streams = [
            {"name": "Source1", "title": "1080p BluRay"},
            {"name": "Source2", "title": "720p WEB-DL"},
            {"name": "Source3", "quality": "HD"},
        ]

        result = client._filter_streams_by_quality(streams, "720p")

        # 720p and HD should be first
        assert result[0]["title"] == "720p WEB-DL"

    def test_filter_streams_any(self):
        """Test that 'any' quality returns all streams unchanged."""
        client = StremioClient("test@example.com", "password")

        streams = [
            {"name": "Source1", "title": "1080p"},
            {"name": "Source2", "title": "720p"},
        ]

        result = client._filter_streams_by_quality(streams, "any")

        assert result == streams

    def test_filter_streams_preserves_all(self):
        """Test that filtering preserves all streams (just reorders)."""
        client = StremioClient("test@example.com", "password")

        streams = [
            {"name": "A", "title": "720p"},
            {"name": "B", "title": "1080p"},
            {"name": "C", "title": "480p"},
        ]

        result = client._filter_streams_by_quality(streams, "1080p")

        # All streams should still be present
        assert len(result) == 3
        # 1080p should be first
        assert result[0]["title"] == "1080p"

    def test_filter_streams_quality_in_name(self):
        """Test quality detection in stream name field."""
        client = StremioClient("test@example.com", "password")

        streams = [
            {"name": "1080p BluRay x264", "title": "Movie"},
            {"name": "720p WEB-DL", "title": "Movie"},
        ]

        result = client._filter_streams_by_quality(streams, "1080p")

        assert result[0]["name"] == "1080p BluRay x264"

    def test_filter_streams_quality_field(self):
        """Test quality detection in quality field."""
        client = StremioClient("test@example.com", "password")

        streams = [
            {"name": "Source", "title": "Movie", "quality": "1080p"},
            {"name": "Source", "title": "Movie", "quality": "720p"},
        ]

        result = client._filter_streams_by_quality(streams, "1080p")

        assert result[0]["quality"] == "1080p"


class TestStreamAddonFiltering:
    """Tests for stream addon filtering."""

    def test_filter_stream_addons_provides_stream(self):
        """Test filtering addons that provide stream resource."""
        client = StremioClient("test@example.com", "password")

        addons = [
            {
                "manifest": {
                    "name": "TestAddon",
                    "id": "test",
                    "resources": ["stream"],
                    "types": ["movie"],
                },
                "transportUrl": "https://test.com/manifest.json",
            },
            {
                "manifest": {
                    "name": "MetaOnly",
                    "id": "meta",
                    "resources": ["meta"],
                    "types": ["movie"],
                },
                "transportUrl": "https://meta.com/manifest.json",
            },
        ]

        result = client._filter_stream_addons(addons, "movie", "tt1234567")

        assert len(result) == 1
        assert result[0]["name"] == "TestAddon"

    def test_filter_stream_addons_type_match(self):
        """Test filtering addons by content type."""
        client = StremioClient("test@example.com", "password")

        addons = [
            {
                "manifest": {
                    "name": "MovieAddon",
                    "id": "movies",
                    "resources": ["stream"],
                    "types": ["movie"],
                },
                "transportUrl": "https://movies.com/manifest.json",
            },
            {
                "manifest": {
                    "name": "SeriesAddon",
                    "id": "series",
                    "resources": ["stream"],
                    "types": ["series"],
                },
                "transportUrl": "https://series.com/manifest.json",
            },
        ]

        result = client._filter_stream_addons(addons, "series", "tt1234567")

        assert len(result) == 1
        assert result[0]["name"] == "SeriesAddon"

    def test_filter_stream_addons_id_prefix(self):
        """Test filtering addons by ID prefix."""
        client = StremioClient("test@example.com", "password")

        addons = [
            {
                "manifest": {
                    "name": "IMDBAddon",
                    "id": "imdb",
                    "resources": ["stream"],
                    "types": ["movie"],
                    "idPrefixes": ["tt"],
                },
                "transportUrl": "https://imdb.com/manifest.json",
            },
            {
                "manifest": {
                    "name": "KitsuAddon",
                    "id": "kitsu",
                    "resources": ["stream"],
                    "types": ["movie"],
                    "idPrefixes": ["kitsu:"],
                },
                "transportUrl": "https://kitsu.com/manifest.json",
            },
        ]

        result = client._filter_stream_addons(addons, "movie", "tt1234567")

        assert len(result) == 1
        assert result[0]["name"] == "IMDBAddon"


class TestGetStreamsIntegration:
    """Integration tests for get_streams with preferences."""

    @pytest.mark.asyncio
    async def test_get_streams_uses_client_preferences(self):
        """Regression: preferences set on the client apply with no per-call args."""
        client = StremioClient("test@example.com", "password")
        client._auth_key = "test_key"
        client.addon_order = ["Addon2", "Addon1"]
        client.quality_preference = "1080p"

        mock_addons = [
            {
                "manifest": {
                    "name": "Addon1",
                    "id": "addon1",
                    "resources": ["stream"],
                    "types": ["movie"],
                },
                "transportUrl": "https://addon1.com/manifest.json",
            },
            {
                "manifest": {
                    "name": "Addon2",
                    "id": "addon2",
                    "resources": ["stream"],
                    "types": ["movie"],
                },
                "transportUrl": "https://addon2.com/manifest.json",
            },
        ]

        mock_streams = [
            {"name": "720p", "title": "720p WEB", "url": "http://test.com/720.mp4"},
            {"name": "1080p", "title": "1080p BluRay", "url": "http://test.com/1.mp4"},
        ]

        with patch.object(
            client, "async_get_addon_collection", return_value=mock_addons
        ), patch.object(
            client, "_fetch_streams_from_addons", return_value=mock_streams
        ) as mock_fetch:
            result = await client.async_get_streams(
                media_id="tt1234567", media_type="movie"
            )

        queried = [a["name"] for a in mock_fetch.call_args.args[0]]
        assert queried == ["Addon2", "Addon1"]
        assert result[0]["title"] == "1080p BluRay"

    @pytest.mark.asyncio
    async def test_get_streams_with_quality_preference(self):
        """Test get_streams applies quality preference."""
        client = StremioClient("test@example.com", "password")
        client._auth_key = "test_key"
        client.quality_preference = "1080p"

        mock_addons = [
            {
                "manifest": {
                    "name": "TestAddon",
                    "id": "test",
                    "resources": ["stream"],
                    "types": ["movie"],
                },
                "transportUrl": "https://test.com/manifest.json",
            },
        ]

        mock_streams = [
            {"name": "720p", "title": "720p WEB", "url": "http://test.com/720.mp4"},
            {
                "name": "1080p",
                "title": "1080p BluRay",
                "url": "http://test.com/1080.mp4",
            },
        ]

        with patch.object(
            client, "async_get_addon_collection", return_value=mock_addons
        ), patch.object(
            client, "_fetch_streams_from_addons", return_value=mock_streams
        ):
            result = await client.async_get_streams(
                media_id="tt1234567",
                media_type="movie",
            )

            # 1080p should be first
            assert result[0]["title"] == "1080p BluRay"
            # 720p should still be included
            assert len(result) == 2


class TestContinueWatchingSort:
    """Regression: continue watching sorts by lastWatched only."""

    @pytest.mark.asyncio
    async def test_sort_ignores_watched_bitfield_and_missing_last_watched(self):
        """A `watched` bitfield or missing lastWatched must not crash or win."""
        client = StremioClient("test@example.com", "password")
        client._auth_key = "test_key"

        raw_items = [
            {
                "_id": "tt0903747",
                "name": "Series",
                "type": "series",
                "state": {
                    "timeWatched": 100000,
                    "timeOffset": 100000,
                    "lastWatched": "2024-01-01T00:00:00.000Z",
                    "watched": "tt0903747:1:5:5:eJyrVkrLzEktUrJS",
                },
            },
            {
                "_id": "tt0000001",
                "name": "No Timestamp",
                "type": "movie",
                "state": {"timeWatched": 50000, "timeOffset": 50000},
            },
            {
                "_id": "tt0000002",
                "name": "Latest",
                "type": "movie",
                "state": {
                    "timeWatched": 10000,
                    "timeOffset": 10000,
                    "lastWatched": "2024-06-01T00:00:00.000Z",
                },
            },
        ]

        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"result": raw_items})
        session = MagicMock()
        session.post.return_value.__aenter__ = AsyncMock(return_value=response)
        session.post.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch.object(client, "_get_session", AsyncMock(return_value=session)):
            result = await client.async_get_continue_watching()

        assert [item["imdb_id"] for item in result] == [
            "tt0000002",
            "tt0903747",
            "tt0000001",
        ]
        assert result[1]["watched_at"] == "2024-01-01T00:00:00.000Z"
        assert result[2]["watched_at"] is None

    def test_membership_follows_stremio_rule(self):
        """In iff timeOffset > 0 and (not removed or temp)."""
        client = StremioClient("test@example.com", "password")
        raw_items = [
            {
                "_id": "tt0000001",
                "state": {"timeOffset": 0, "timeWatched": 5000, "flaggedWatched": 1},
            },
            {
                "_id": "tt0000002",
                "removed": True,
                "temp": True,
                "state": {"timeOffset": 5000},
            },
            {"_id": "tt0000003", "removed": True, "state": {"timeOffset": 5000}},
        ]
        result = client._continue_watching_from(raw_items, 10)
        assert [item["imdb_id"] for item in result] == ["tt0000002"]


class TestMillisecondConversion:
    """Regression: Stremio stores times in ms; the client exposes seconds."""

    def test_process_library_items_converts_ms_to_seconds(self):
        """Raw ms timeOffset/duration become integer seconds."""
        client = StremioClient("test@example.com", "password")
        raw = [
            {
                "_id": "tt0111161",
                "name": "Movie",
                "type": "movie",
                "state": {"timeOffset": 3600000, "duration": 7200000},
            }
        ]

        result = client._process_library_items(raw)

        assert result[0]["progress"] == 3600
        assert result[0]["duration"] == 7200

    @pytest.mark.asyncio
    async def test_update_watch_progress_writes_ms(self):
        """Seconds from callers are written to Stremio as ms."""
        client = StremioClient("test@example.com", "password")
        client._auth_key = "test_key"

        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"result": {"success": True}})
        session = MagicMock()
        session.post.return_value.__aenter__ = AsyncMock(return_value=response)
        session.post.return_value.__aexit__ = AsyncMock(return_value=False)

        with (
            patch.object(client, "_get_session", AsyncMock(return_value=session)),
            patch.object(
                client,
                "async_find_existing_item",
                AsyncMock(return_value={"_id": "tt0111161", "state": {}}),
            ),
        ):
            assert await client.async_update_watch_progress(
                "tt0111161", progress=120
            )

        state = session.post.call_args.kwargs["json"]["changes"][0]["state"]
        assert state["timeOffset"] == 120000


class TestPlaybackStateWrites:
    """Regression: playback writes must not destroy existing Stremio state."""

    async def _write(self, method, existing_state, **kwargs):
        client = StremioClient("test@example.com", "password")
        client._auth_key = "test_key"
        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"result": {"success": True}})
        session = MagicMock()
        session.post.return_value.__aenter__ = AsyncMock(return_value=response)
        session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        item = {"_id": "tt0903747", "state": dict(existing_state)}
        with (
            patch.object(client, "_get_session", AsyncMock(return_value=session)),
            patch.object(
                client, "async_find_existing_item", AsyncMock(return_value=item)
            ),
        ):
            assert await getattr(client, method)("tt0903747", **kwargs)
        return session.post.call_args.kwargs["json"]["changes"][0]["state"]

    @pytest.mark.asyncio
    async def test_set_watching_without_progress_keeps_resume_position(self):
        state = await self._write(
            "async_set_currently_watching",
            {"video_id": "tt0903747", "timeOffset": 2400000},
        )
        assert state["timeOffset"] == 2400000

    @pytest.mark.asyncio
    async def test_set_watching_new_episode_without_progress_starts_fresh(self):
        state = await self._write(
            "async_set_currently_watching",
            {"video_id": "tt0903747:2:3", "timeOffset": 2400000},
            media_type="series",
            season=2,
            episode=4,
        )
        assert state["video_id"] == "tt0903747:2:4"
        assert state["timeOffset"] == 1

    @pytest.mark.asyncio
    async def test_mark_watched_keeps_watched_episodes_bitfield(self):
        bitfield = "tt0903747:2:3:20:eJyrVkrOz0lNyU9JLUpVsjI0MjA2NDE0MjEwsLQwNbI0rQUAk0kHtg=="
        state = await self._write(
            "async_mark_watched",
            {"video_id": "tt0903747:2:3", "watched": bitfield},
            media_type="series",
            season=2,
            episode=3,
        )
        assert state["watched"] == bitfield
        assert state["flaggedWatched"] == 1

    @pytest.mark.asyncio
    async def test_mark_watched_clears_resume_position(self):
        state = await self._write(
            "async_mark_watched", {"timeOffset": 2400000}, duration=2700
        )
        assert state["timeOffset"] == 0
        assert state["flaggedWatched"] == 1


class TestTempItems:
    """Titles Stremio doesn't have are recorded as removed + temp."""

    @staticmethod
    def _client(meta_status=200, meta=None, existing=None):
        client = StremioClient("test@example.com", "password")
        client._auth_key = "test_key"

        def _ctx(response):
            ctx = MagicMock()
            ctx.__aenter__ = AsyncMock(return_value=response)
            ctx.__aexit__ = AsyncMock(return_value=False)
            return ctx

        meta_response = MagicMock(status=meta_status)
        meta_response.json = AsyncMock(return_value={"meta": meta or {}})
        put_response = MagicMock(status=200)
        put_response.json = AsyncMock(return_value={"result": {"success": True}})
        session = MagicMock()
        session.get = MagicMock(return_value=_ctx(meta_response))
        session.post = MagicMock(return_value=_ctx(put_response))
        patches = (
            patch.object(client, "_get_session", AsyncMock(return_value=session)),
            patch.object(
                client, "async_find_existing_item", AsyncMock(return_value=existing)
            ),
        )
        return client, session, patches

    @pytest.mark.asyncio
    async def test_new_series_recorded_as_temp(self):
        client, session, (p1, p2) = self._client(
            meta={"name": "Show", "type": "series", "poster": "https://img/p.jpg"}
        )
        with p1, p2:
            assert await client.async_set_currently_watching(
                "tt0903747", media_type="series", season=1, episode=2
            )
        item = session.post.call_args.kwargs["json"]["changes"][0]
        assert (item["name"], item["removed"], item["temp"]) == ("Show", True, True)
        assert item["state"]["video_id"] == "tt0903747:1:2"
        assert item["state"]["timeOffset"] > 0

    @pytest.mark.asyncio
    async def test_existing_temp_item_stays_out_of_library(self):
        existing = {"_id": "tt1", "removed": True, "temp": True, "state": {}}
        client, session, (p1, p2) = self._client(existing=existing)
        with p1, p2:
            assert await client.async_update_watch_progress("tt1", progress=60)
        item = session.post.call_args.kwargs["json"]["changes"][0]
        assert item["removed"] is True
        session.get.assert_not_called()

    @pytest.mark.asyncio
    async def test_unknown_title_is_not_written(self):
        client, session, (p1, p2) = self._client(meta_status=404)
        with p1, p2:
            assert not await client.async_set_currently_watching("tt404")
        session.post.assert_not_called()


class TestFinishedLeavesContinueWatching:
    """A title the tracker finishes (mark_watched) drops out of Continue Watching."""

    @pytest.mark.asyncio
    async def test_finished_title_not_listed(self):
        client = StremioClient("test@example.com", "password")
        client._auth_key = "test_key"
        stored = {
            "_id": "tt1",
            "type": "movie",
            "removed": True,
            "temp": True,
            "state": {"timeOffset": 2400000, "duration": 2700000},
        }
        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"result": {"success": True}})
        session = MagicMock()
        session.post.return_value.__aenter__ = AsyncMock(return_value=response)
        session.post.return_value.__aexit__ = AsyncMock(return_value=False)
        with (
            patch.object(client, "_get_session", AsyncMock(return_value=session)),
            patch.object(
                client, "async_find_existing_item", AsyncMock(return_value=stored)
            ),
        ):
            assert client._continue_watching_from([stored], 10)
            await client.async_mark_watched("tt1", progress=2600, duration=2700)

        written = session.post.call_args.kwargs["json"]["changes"][0]
        assert written["state"]["timeOffset"] == 0
        assert client._continue_watching_from([written], 10) == []


class TestSerialisedWrites:
    """Library read-modify-writes for one title run one at a time."""

    @pytest.mark.asyncio
    async def test_same_title_updates_do_not_interleave(self):
        client = StremioClient("test@example.com", "password")
        client._auth_key = "test_key"
        order: list[str] = []

        async def _read(media_id):
            order.append(f"read {media_id}")
            await asyncio.sleep(0)
            return {"_id": media_id, "state": {}}

        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"result": {"success": True}})

        def _post(*_args, **kwargs):
            order.append(f"write {kwargs['json']['changes'][0]['_id']}")
            ctx = MagicMock()
            ctx.__aenter__ = AsyncMock(return_value=response)
            ctx.__aexit__ = AsyncMock(return_value=False)
            return ctx

        session = MagicMock()
        session.post.side_effect = _post
        with (
            patch.object(client, "_get_session", AsyncMock(return_value=session)),
            patch.object(client, "async_find_existing_item", side_effect=_read),
        ):
            await asyncio.gather(
                client.async_set_currently_watching("tt1"),
                client.async_update_watch_progress("tt1", progress=60),
            )

        assert order == ["read tt1", "write tt1", "read tt1", "write tt1"]


class TestSingleLibraryFetch:
    """Regression: one datastoreGet per poll serves library and continue watching."""

    @pytest.mark.asyncio
    async def test_library_and_continue_watching_single_request(self):
        """Both lists come from one POST; an item with state None does not crash."""
        client = StremioClient("test@example.com", "password")
        client._auth_key = "test_key"

        raw_items = [
            {
                "_id": "tt0000001",
                "name": "Watching",
                "type": "movie",
                "state": {"timeWatched": 5000, "timeOffset": 5000},
            },
            {"_id": "tt0000002", "name": "No State", "type": "movie", "state": None},
        ]

        response = MagicMock(status=200)
        response.json = AsyncMock(return_value={"result": raw_items})
        session = MagicMock()
        session.post.return_value.__aenter__ = AsyncMock(return_value=response)
        session.post.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch.object(client, "_get_session", AsyncMock(return_value=session)):
            library, watching = await client.async_get_library_and_continue_watching()

        assert session.post.call_count == 1
        assert [i["imdb_id"] for i in library] == ["tt0000001", "tt0000002"]
        assert [i["imdb_id"] for i in watching] == ["tt0000001"]
        assert watching[0]["progress"] == 5


def _session_with(*responses):
    """Mock session whose successive POSTs return (status, json body)."""
    session = MagicMock()
    ctxs = []
    for status, body in responses:
        resp = MagicMock(status=status)
        resp.json = AsyncMock(return_value=body)
        resp.text = AsyncMock(return_value="")
        ctx = MagicMock()
        ctx.__aenter__ = AsyncMock(return_value=resp)
        ctx.__aexit__ = AsyncMock(return_value=False)
        ctxs.append(ctx)
    session.post.side_effect = ctxs
    return session


class TestSessionExpiry:
    """Regression: an expired authKey triggers one automatic re-login."""

    @pytest.mark.asyncio
    async def test_401_relogs_in_and_retries_with_new_key(self):
        """datastoreGet 401 -> login -> retry with the new authKey succeeds."""
        client = StremioClient("test@example.com", "password")
        client._auth_key = "old_key"
        session = _session_with(
            (401, None),
            (200, {"result": {"authKey": "new_key", "_id": "u1"}}),
            (200, {"result": [{"_id": "tt1", "name": "M", "type": "movie"}]}),
        )

        with patch.object(client, "_get_session", AsyncMock(return_value=session)):
            library = await client.async_get_library()

        assert [i["imdb_id"] for i in library] == ["tt1"]
        calls = session.post.call_args_list
        assert len(calls) == 3
        assert calls[0].kwargs["json"]["authKey"] == "old_key"
        assert calls[2].kwargs["json"]["authKey"] == "new_key"
        assert client._auth_key == "new_key"

    @pytest.mark.asyncio
    async def test_401_and_failed_relogin_raises_auth_error(self):
        """If the re-login is refused too, StremioAuthError reaches the caller."""
        from custom_components.stremio.stremio_client import StremioAuthError

        client = StremioClient("test@example.com", "password")
        client._auth_key = "old_key"
        session = _session_with((401, None), (401, None))

        with (
            patch.object(client, "_get_session", AsyncMock(return_value=session)),
            pytest.raises(StremioAuthError),
        ):
            await client.async_get_library()

        assert session.post.call_count == 2
