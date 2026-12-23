"""Tests for setting up SMA Tracker and its notifications."""
from __future__ import annotations

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sma_tracker.const import (
    CONF_CROSS_NOTIFICATION_ENABLED,
    CONF_NOTIFICATION_ENABLED,
    CONF_NOTIFICATION_MINIMAL,
    CONF_SUMMARY_ENABLED,
    DOMAIN,
)

from .conftest import URL, chart_payload

ENTITY_ID = "sensor.dax_sma5_distance"


def _entry(data: dict) -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, title="DAX", unique_id="^GDAXI_5", data=data)


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_and_unload(
    hass: HomeAssistant,
    yahoo: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
    entity_registry: er.EntityRegistry,
) -> None:
    """The sensor shows the distance on a service device and goes away on unload."""
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "10.0"
    assert state.attributes["friendly_name"] == "DAX SMA5 distance"
    assert state.attributes["unit_of_measurement"] == "%"
    assert state.attributes["current_price"] == 110.0
    assert state.attributes["sma_value"] == 100.0
    assert state.attributes["currency"] == "EUR"

    entity = entity_registry.async_get(ENTITY_ID)
    assert entity.unique_id == "sma_tracker_^GDAXI_5"
    device = device_registry.async_get(entity.device_id)
    assert device.name == "DAX"
    assert device.entry_type is dr.DeviceEntryType.SERVICE

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_retry(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """Setup is retried when Yahoo Finance can't be reached."""
    aioclient_mock.get(URL, status=503)
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_unavailable_after_failed_update(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The sensor becomes unavailable when an update fails and recovers after."""
    aioclient_mock.get(URL, json=chart_payload([100.0] * 10, price=110.0))
    await _setup(hass, config_entry)

    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, status=500)
    freezer.tick(timedelta(minutes=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == "unavailable"

    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, json=chart_payload([100.0] * 10, price=99.0))
    freezer.tick(timedelta(minutes=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == "-1.0"


async def test_cross_signal(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Falling below the SMA sends a sell signal; the first reading sends nothing."""
    config_entry = _entry({**config_entry.data, CONF_CROSS_NOTIFICATION_ENABLED: True})
    calls = async_mock_service(hass, "notify", "test")
    aioclient_mock.get(URL, json=chart_payload([100.0] * 10, price=110.0))
    await _setup(hass, config_entry)
    assert calls == []

    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, json=chart_payload([100.0] * 10, price=95.0))
    freezer.tick(timedelta(minutes=61))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert len(calls) == 1
    assert calls[0].data["title"] == "SMA Tracker Verkaufssignal"
    assert "DAX</b> auf/unter SMA5 gefallen" in calls[0].data["message"]
    assert "Kurs: 95.00 EUR" in calls[0].data["message"]


async def test_daily_summary(
    hass: HomeAssistant,
    yahoo: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The summary is sent at the notification time on weekdays only."""
    # Entries from before 0.5.0 only have the combined switch.
    data = {**config_entry.data, CONF_NOTIFICATION_ENABLED: True, CONF_NOTIFICATION_MINIMAL: True}
    data.pop(CONF_SUMMARY_ENABLED)
    data.pop(CONF_CROSS_NOTIFICATION_ENABLED)
    config_entry = _entry(data)
    calls = async_mock_service(hass, "notify", "test")

    # Friday, 21:59 local time.
    local_tz = dt_util.get_default_time_zone()
    freezer.move_to(dt_util.as_utc(datetime(2026, 12, 18, 21, 59, tzinfo=local_tz)))
    await _setup(hass, config_entry)

    freezer.tick(timedelta(minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 1
    assert calls[0].data["title"] == "SMA Tracker Übersicht"
    assert calls[0].data["message"] == (
        '🟩 <b>DAX</b>: <b><font color="#00FF00">↑ +10.00 %</font></b>'
    )

    # Saturday: no summary.
    freezer.tick(timedelta(days=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 1


async def test_remove_entry(
    hass: HomeAssistant, yahoo: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """Removing the entry removes its entity and stored SMA side."""
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID) is None
    assert config_entry.entry_id not in hass.data.get(f"{DOMAIN}_sma_side", {})
