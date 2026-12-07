"""Tests for saving VLC playback progress to Stremio."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.stremio.playback_tracker import (
    DATA_TRACKERS,
    VLC_APP_ID,
    TrackedMedia,
    async_start_tracking,
    live_position,
)

ATV = "media_player.media_apple_tv"


def _vlc(state="playing", position=0, title="Show S01E04", duration=2889, at=None):
    return {
        "app_id": VLC_APP_ID,
        "app_name": "VLC",
        "media_title": title,
        "media_duration": duration,
        "media_position": position,
        "media_position_updated_at": (at or dt_util.utcnow()).isoformat(),
    }


class TestLivePosition:
    def test_playing_adds_elapsed_time(self):
        at = dt_util.utcnow() - timedelta(seconds=30)
        state = State(ATV, "playing", _vlc(position=100, at=at))
        assert 129 <= live_position(state) <= 131

    def test_paused_uses_reported_position(self):
        at = dt_util.utcnow() - timedelta(seconds=30)
        assert live_position(State(ATV, "paused", _vlc(position=201, at=at))) == 201

    def test_clamped_to_duration(self):
        at = dt_util.utcnow() - timedelta(hours=2)
        state = State(ATV, "playing", _vlc(position=100, at=at, duration=500))
        assert live_position(state) == 500


def _client():
    """Client mock; client.saves records every save as seconds plus finished."""
    client = MagicMock()
    client.saves = AsyncMock(return_value=True)

    def _recorder(finished):
        async def _save(**kwargs):
            return await client.saves(**kwargs, finished=finished)

        return _save

    client.async_update_watch_progress = AsyncMock(side_effect=_recorder(False))
    client.async_mark_watched = AsyncMock(side_effect=_recorder(True))
    return client


async def _start(hass, client, media=None, title_before=None):
    tracker = async_start_tracking(
        hass, client, ATV, media or TrackedMedia("tt1", "movie"), title_before
    )
    await hass.async_block_till_done()
    return tracker


class TestTracker:
    async def test_pause_saves_position(self, hass: HomeAssistant):
        client = _client()
        hass.states.async_set(ATV, "idle", {})
        await _start(hass, client)

        hass.states.async_set(ATV, "playing", _vlc(position=0))
        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=201))
        await hass.async_block_till_done()

        kwargs = client.saves.call_args.kwargs
        assert kwargs["media_id"] == "tt1"
        assert kwargs["progress"] == 201
        assert kwargs["duration"] == 2889
        assert kwargs["finished"] is False

    async def test_interval_saves_live_position(self, hass: HomeAssistant):
        client = _client()
        await _start(hass, client)
        at = dt_util.utcnow() - timedelta(seconds=120)
        hass.states.async_set(ATV, "playing", _vlc(position=0, at=at))
        await hass.async_block_till_done()
        client.saves.assert_not_called()

        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=61))
        await hass.async_block_till_done()
        position = client.saves.call_args.kwargs["progress"]
        # 120 s since the position was reported (the timer fires; the clock is real)
        assert 120 <= position <= 122

    async def test_stop_saves_last_position_and_ends(self, hass: HomeAssistant):
        client = _client()
        await _start(hass, client)
        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=600))
        await hass.async_block_till_done()
        hass.states.async_set(ATV, "idle", {"app_id": VLC_APP_ID})
        await hass.async_block_till_done()

        assert client.saves.call_args.kwargs["progress"] == 600
        assert ATV not in hass.data[DATA_TRACKERS]

    async def test_near_end_marks_finished(self, hass: HomeAssistant):
        client = _client()
        await _start(hass, client)
        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=2800))
        await hass.async_block_till_done()
        assert client.saves.call_args.kwargs["finished"] is True

    async def test_previous_vlc_file_is_ignored(self, hass: HomeAssistant):
        client = _client()
        await _start(hass, client, title_before="Old file")
        hass.states.async_set(
            ATV, "paused", _vlc(state="paused", position=900, title="Old file")
        )
        await hass.async_block_till_done()
        client.saves.assert_not_called()

        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=50, title="New"))
        await hass.async_block_till_done()
        assert client.saves.call_args.kwargs["progress"] == 50

    async def test_resume_point_kept_while_skipping_ahead(self, hass: HomeAssistant):
        client = _client()
        await _start(hass, client, TrackedMedia("tt1", "movie", saved_position=2520))
        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=40))
        await hass.async_block_till_done()
        client.saves.assert_not_called()

        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=2600))
        await hass.async_block_till_done()
        assert client.saves.call_args.kwargs["progress"] == 2600

    async def test_other_app_ends_without_save_before_start(self, hass: HomeAssistant):
        client = _client()
        await _start(hass, client)
        hass.states.async_set(ATV, "playing", {"app_id": "com.netflix.Netflix"})
        await hass.async_block_till_done()
        client.saves.assert_not_called()

    async def test_new_handover_replaces_tracker(self, hass: HomeAssistant):
        client = _client()
        first = await _start(hass, client)
        second = await _start(hass, client, TrackedMedia("tt2", "movie"))
        assert hass.data[DATA_TRACKERS][ATV] is second
        assert first is not second


class TestTrackerEdgeCases:
    async def test_stop_saves_final_live_position(self, hass: HomeAssistant, freezer):
        # The last update said 600 s; VLC played on for 40 s before stopping
        client = _client()
        await _start(hass, client)
        hass.states.async_set(ATV, "playing", _vlc(position=600))
        await hass.async_block_till_done()
        freezer.tick(timedelta(seconds=40))
        hass.states.async_set(ATV, "idle", {"app_id": VLC_APP_ID})
        await hass.async_block_till_done()

        assert client.saves.call_args.kwargs["progress"] == 640

    async def test_same_title_after_a_gap_is_tracked(self, hass: HomeAssistant):
        # Handing over the file VLC was already showing: VLC closes it, then
        # opens the "same" title again from the start
        client = _client()
        await _start(hass, client, title_before="Show S01E04")
        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=900))
        await hass.async_block_till_done()
        hass.states.async_set(ATV, "idle", {"app_id": VLC_APP_ID})
        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=30))
        await hass.async_block_till_done()

        assert client.saves.call_args.kwargs["progress"] == 30

    async def test_same_title_restarted_from_position_is_tracked(
        self, hass: HomeAssistant
    ):
        client = _client()
        async_start_tracking(
            hass,
            client,
            ATV,
            TrackedMedia("tt1", "movie"),
            title_before="Show S01E04",
            position_before=900,
        )
        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=902))
        await hass.async_block_till_done()
        client.saves.assert_not_called()

        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=2))
        await hass.async_block_till_done()
        assert client.saves.call_args.kwargs["progress"] == 2

    async def test_unload_saves_and_stops_only_that_clients_trackers(
        self, hass: HomeAssistant
    ):
        from custom_components.stremio.playback_tracker import async_stop_tracking

        other_atv = "media_player.bedroom_apple_tv"
        client, other_client = _client(), _client()
        await _start(hass, client)
        async_start_tracking(hass, other_client, other_atv, TrackedMedia("tt2"))
        hass.states.async_set(ATV, "playing", _vlc(position=300))
        await hass.async_block_till_done()

        await async_stop_tracking(hass, client)

        assert client.saves.await_args.kwargs["progress"] >= 300
        assert ATV not in hass.data[DATA_TRACKERS]
        assert other_atv in hass.data[DATA_TRACKERS]
        # A stopped tracker ignores later VLC updates
        calls = client.saves.await_count
        hass.states.async_set(ATV, "paused", _vlc(state="paused", position=900))
        await hass.async_block_till_done()
        assert client.saves.await_count == calls
