"""Tests for Stremio binary sensor entities."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from unittest.mock import MagicMock

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.core import HomeAssistant

from custom_components.stremio.const import DOMAIN
from custom_components.stremio.binary_sensor import (
    StremioBinarySensor,
    BINARY_SENSOR_TYPES,
    async_setup_entry,
)

from .conftest import MOCK_LIBRARY_ITEMS, MOCK_CONTINUE_WATCHING


class TestIsWatchingBinarySensor:
    """Tests for the is_watching binary sensor."""

    @pytest.fixture
    def is_watching_sensor(self, mock_coordinator, mock_config_entry):
        """Create is_watching sensor for testing."""
        description = next(d for d in BINARY_SENSOR_TYPES if d.key == "is_watching")
        sensor = StremioBinarySensor(mock_coordinator, mock_config_entry, description)
        return sensor

    @pytest.mark.asyncio
    async def test_is_on_when_watching(
        self, hass: HomeAssistant, mock_coordinator, is_watching_sensor
    ):
        """Test sensor is on when media is being watched."""
        mock_coordinator.data = {
            "current_watching": {
                "title": "Test Movie",
                "type": "movie",
                "progress_percent": 50,
            }
        }
        is_watching_sensor.hass = hass

        assert is_watching_sensor.is_on is True

    @pytest.mark.asyncio
    async def test_is_off_when_not_watching(
        self, hass: HomeAssistant, mock_coordinator, is_watching_sensor
    ):
        """Test sensor is off when no media is being watched."""
        mock_coordinator.data = {"current_watching": None}
        is_watching_sensor.hass = hass

        assert is_watching_sensor.is_on is False

    @pytest.mark.asyncio
    async def test_device_class(self, is_watching_sensor):
        """Test sensor device class."""
        assert is_watching_sensor.device_class == BinarySensorDeviceClass.RUNNING

    @pytest.mark.asyncio
    async def test_unique_id(self, mock_config_entry, is_watching_sensor):
        """Test sensor unique ID."""
        assert is_watching_sensor.unique_id is not None
        assert mock_config_entry.entry_id in is_watching_sensor.unique_id
        assert "is_watching" in is_watching_sensor.unique_id

    @pytest.mark.asyncio
    async def test_extra_state_attributes(
        self, hass: HomeAssistant, mock_coordinator, is_watching_sensor
    ):
        """Test extra state attributes."""
        mock_coordinator.data = {
            "current_watching": {
                "title": "Test Movie",
                "type": "movie",
                "progress_percent": 75,
            }
        }
        is_watching_sensor.hass = hass

        attrs = is_watching_sensor.extra_state_attributes

        assert attrs is not None
        assert attrs.get("title") == "Test Movie"
        assert attrs.get("type") == "movie"
        assert attrs.get("progress_percent") == 75


class TestHasContinueWatchingBinarySensor:
    """Tests for the has_continue_watching binary sensor."""

    @pytest.fixture
    def continue_watching_sensor(self, mock_coordinator, mock_config_entry):
        """Create has_continue_watching sensor for testing."""
        description = next(
            d for d in BINARY_SENSOR_TYPES if d.key == "has_continue_watching"
        )
        sensor = StremioBinarySensor(mock_coordinator, mock_config_entry, description)
        return sensor

    @pytest.mark.asyncio
    async def test_is_on_when_has_continue_watching(
        self, hass: HomeAssistant, mock_coordinator, continue_watching_sensor
    ):
        """Test sensor is on when there are items to continue watching."""
        mock_coordinator.data = {
            "continue_watching": MOCK_CONTINUE_WATCHING,
        }
        continue_watching_sensor.hass = hass

        assert continue_watching_sensor.is_on is True

    @pytest.mark.asyncio
    async def test_is_off_when_no_continue_watching(
        self, hass: HomeAssistant, mock_coordinator, continue_watching_sensor
    ):
        """Test sensor is off when no items to continue watching."""
        mock_coordinator.data = {
            "continue_watching": [],
        }
        continue_watching_sensor.hass = hass

        assert continue_watching_sensor.is_on is False

    @pytest.mark.asyncio
    async def test_extra_state_attributes(
        self, hass: HomeAssistant, mock_coordinator, continue_watching_sensor
    ):
        """Test extra state attributes contain count."""
        mock_coordinator.data = {
            "continue_watching": MOCK_CONTINUE_WATCHING,
        }
        continue_watching_sensor.hass = hass

        attrs = continue_watching_sensor.extra_state_attributes

        assert attrs is not None
        assert "count" in attrs
        assert attrs["count"] == len(MOCK_CONTINUE_WATCHING)


class TestHasNewEpisodesBinarySensor:
    """Tests for the has_new_episodes binary sensor."""

    @pytest.fixture
    def new_episodes_sensor(self, mock_coordinator, mock_config_entry):
        """Create has_new_episodes sensor for testing."""
        description = next(
            d for d in BINARY_SENSOR_TYPES if d.key == "has_new_episodes"
        )
        sensor = StremioBinarySensor(mock_coordinator, mock_config_entry, description)
        return sensor

    def test_named_series_in_progress_with_unchanged_unique_id(
        self, mock_config_entry, new_episodes_sensor
    ):
        """It is named for what it measures; key/unique_id stay for old installs."""
        translations = json.loads(
            (
                Path(__file__).parent.parent
                / "custom_components/stremio/translations/en.json"
            ).read_text(encoding="utf-8")
        )
        assert (
            translations["entity"]["binary_sensor"]["has_new_episodes"]["name"]
            == "Series In Progress"
        )
        assert new_episodes_sensor.entity_description.name == "Series In Progress"
        assert (
            new_episodes_sensor.unique_id
            == f"{mock_config_entry.entry_id}_has_new_episodes"
        )

    @pytest.mark.asyncio
    async def test_is_on_when_has_series_in_continue_watching(
        self, hass: HomeAssistant, mock_coordinator, new_episodes_sensor
    ):
        """Test sensor is on when there are series with unwatched episodes."""
        mock_coordinator.data = {
            "continue_watching": [
                {
                    "id": "series:tt1234567",
                    "imdb_id": "tt1234567",
                    "title": "Test Series",
                    "type": "series",
                    "season": 1,
                    "episode": 3,
                    "progress": 1200,
                    "duration": 3600,
                },
            ],
        }
        new_episodes_sensor.hass = hass

        assert new_episodes_sensor.is_on is True

    @pytest.mark.asyncio
    async def test_is_off_when_no_series_in_continue_watching(
        self, hass: HomeAssistant, mock_coordinator, new_episodes_sensor
    ):
        """Test sensor is off when no series in continue watching."""
        mock_coordinator.data = {
            "continue_watching": [
                {
                    "id": "movie:tt7654321",
                    "imdb_id": "tt7654321",
                    "title": "Test Movie",
                    "type": "movie",
                    "progress": 1200,
                    "duration": 7200,
                },
            ],
        }
        new_episodes_sensor.hass = hass

        assert new_episodes_sensor.is_on is False

    @pytest.mark.asyncio
    async def test_is_off_when_continue_watching_empty(
        self, hass: HomeAssistant, mock_coordinator, new_episodes_sensor
    ):
        """Test sensor is off when continue watching is empty."""
        mock_coordinator.data = {
            "continue_watching": [],
        }
        new_episodes_sensor.hass = hass

        assert new_episodes_sensor.is_on is False

    @pytest.mark.asyncio
    async def test_extra_state_attributes(
        self, hass: HomeAssistant, mock_coordinator, new_episodes_sensor
    ):
        """Test extra state attributes contain series list."""
        mock_coordinator.data = {
            "continue_watching": [
                {
                    "id": "series:tt1234567",
                    "imdb_id": "tt1234567",
                    "title": "Test Series",
                    "type": "series",
                    "season": 2,
                    "episode": 5,
                },
                {
                    "id": "series:tt2345678",
                    "imdb_id": "tt2345678",
                    "title": "Another Series",
                    "type": "series",
                    "season": 1,
                    "episode": 1,
                },
                {
                    "id": "movie:tt7654321",
                    "imdb_id": "tt7654321",
                    "title": "Test Movie",
                    "type": "movie",
                },
            ],
        }
        new_episodes_sensor.hass = hass

        attrs = new_episodes_sensor.extra_state_attributes

        assert attrs is not None
        assert "count" in attrs
        assert attrs["count"] == 2  # Only series count
        assert "series" in attrs
        assert len(attrs["series"]) == 2
        assert attrs["series"][0]["title"] == "Test Series"
        assert attrs["series"][1]["title"] == "Another Series"

    @pytest.mark.asyncio
    async def test_deduplicates_series(
        self, hass: HomeAssistant, mock_coordinator, new_episodes_sensor
    ):
        """Test that duplicate series are not counted twice."""
        mock_coordinator.data = {
            "continue_watching": [
                {
                    "id": "series:tt1234567",
                    "imdb_id": "tt1234567",
                    "title": "Test Series",
                    "type": "series",
                    "season": 2,
                    "episode": 5,
                },
                {
                    "id": "series:tt1234567",
                    "imdb_id": "tt1234567",
                    "title": "Test Series",
                    "type": "series",
                    "season": 2,
                    "episode": 4,
                },
            ],
        }
        new_episodes_sensor.hass = hass

        attrs = new_episodes_sensor.extra_state_attributes

        assert attrs["count"] == 1  # Same series, only counted once


class TestBinarySensorSetup:
    """Tests for binary sensor platform setup."""

    @pytest.mark.asyncio
    async def test_async_setup_entry(
        self, hass: HomeAssistant, mock_config_entry, mock_coordinator
    ):
        """Test binary sensor platform setup."""
        hass.data[DOMAIN] = {
            mock_config_entry.entry_id: {
                "coordinator": mock_coordinator,
            }
        }

        async_add_entities = MagicMock()

        await async_setup_entry(hass, mock_config_entry, async_add_entities)

        # Should add binary sensors for each description
        async_add_entities.assert_called_once()
        entities = async_add_entities.call_args[0][0]
        assert len(entities) == len(BINARY_SENSOR_TYPES)


class TestBinarySensorDeviceInfo:
    """Tests for binary sensor device info."""

    @pytest.mark.asyncio
    async def test_device_info(
        self, hass: HomeAssistant, mock_coordinator, mock_config_entry
    ):
        """Test device info is set correctly."""
        description = BINARY_SENSOR_TYPES[0]
        sensor = StremioBinarySensor(mock_coordinator, mock_config_entry, description)
        sensor.hass = hass

        device_info = sensor.device_info

        assert device_info is not None
        assert "identifiers" in device_info
        assert (DOMAIN, mock_config_entry.entry_id) in device_info["identifiers"]
