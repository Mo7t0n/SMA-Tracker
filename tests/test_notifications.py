"""Edge cases of the SMA Tracker notifications."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sma_tracker.const import (
    CONF_CROSS_NOTIFICATION_ENABLED,
    CONF_NOTIFICATION_MINIMAL,
    CONF_NOTIFICATION_SERVICE,
    CONF_NOTIFICATION_TIME,
    CONF_SUMMARY_ENABLED,
    DOMAIN,
)

from .conftest import URL, chart_payload

# Monday, 21:59 local time.
MONDAY_EVENING = datetime(2026, 12, 21, 21, 59)


async def _setup(
    hass: HomeAssistant, entry_data: dict[str, Any], **changes: Any
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, title="DAX", unique_id="^GDAXI_5", data={**entry_data, **changes}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, delta: timedelta) -> None:
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def _local(value: datetime) -> datetime:
    return dt_util.as_utc(value.replace(tzinfo=dt_util.get_default_time_zone()))


async def test_buy_signal(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    entry_data: dict[str, Any],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Rising above the SMA sends a buy signal; minimal keeps only the first line."""
    calls = async_mock_service(hass, "notify", "test")
    aioclient_mock.get(URL, json=chart_payload([100.0] * 10, price=99.0))
    await _setup(
        hass,
        entry_data,
        **{CONF_CROSS_NOTIFICATION_ENABLED: True, CONF_NOTIFICATION_MINIMAL: True},
    )

    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, json=chart_payload([100.0] * 10, price=101.0))
    await _tick(hass, freezer, timedelta(minutes=61))
    assert len(calls) == 1
    assert calls[0].data["title"] == "SMA Tracker Kaufsignal"
    assert "\n" not in calls[0].data["message"]


async def test_summary_trend_and_yellow(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    entry_data: dict[str, Any],
    freezer: FrozenDateTimeFactory,
) -> None:
    """The second summary compares with the price of the first."""
    calls = async_mock_service(hass, "notify", "test")
    freezer.move_to(_local(MONDAY_EVENING))
    aioclient_mock.get(URL, json=chart_payload([100.0] * 10, price=101.0))
    await _setup(hass, entry_data, **{CONF_SUMMARY_ENABLED: True})

    await _tick(hass, freezer, timedelta(minutes=1))
    assert len(calls) == 1
    assert calls[0].data["message"].startswith("🟨 <b>DAX</b>")
    assert "Kurs: 101.00 EUR\n       SMA5: 100.00 EUR" in calls[0].data["message"]

    await _tick(hass, freezer, timedelta(days=1))
    assert len(calls) == 2
    assert "→ +1.00 %" in calls[1].data["message"]


@pytest.mark.parametrize(
    "changes",
    [
        {CONF_NOTIFICATION_TIME: "late"},
        {CONF_NOTIFICATION_SERVICE: "pushover"},
    ],
)
async def test_invalid_settings_send_nothing(
    hass: HomeAssistant,
    yahoo: AiohttpClientMocker,
    entry_data: dict[str, Any],
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    changes: dict[str, str],
) -> None:
    """A bad time or service is logged instead of sent."""
    calls = async_mock_service(hass, "notify", "test")
    freezer.move_to(_local(MONDAY_EVENING))
    entry = await _setup(
        hass,
        entry_data,
        **{CONF_SUMMARY_ENABLED: True, CONF_CROSS_NOTIFICATION_ENABLED: True, **changes},
    )
    await _tick(hass, freezer, timedelta(minutes=1))
    entry.runtime_data.async_set_updated_data(
        {**entry.runtime_data.data, "distance_pct": -1.0}
    )
    await hass.async_block_till_done()
    titles = [call.data["title"] for call in calls]
    assert "SMA Tracker Übersicht" not in titles
    if CONF_NOTIFICATION_SERVICE in changes:
        assert titles == []
    assert "Invalid notification" in caplog.text


async def test_failing_service_is_logged(
    hass: HomeAssistant,
    yahoo: AiohttpClientMocker,
    entry_data: dict[str, Any],
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A notify service that fails doesn't break the integration."""

    async def _fail(call: ServiceCall) -> None:
        raise HomeAssistantError("down")

    hass.services.async_register("notify", "test", _fail)
    freezer.move_to(_local(MONDAY_EVENING))
    entry = await _setup(
        hass,
        entry_data,
        **{CONF_SUMMARY_ENABLED: True, CONF_CROSS_NOTIFICATION_ENABLED: True},
    )
    await _tick(hass, freezer, timedelta(minutes=1))
    entry.runtime_data.async_set_updated_data(
        {**entry.runtime_data.data, "distance_pct": -1.0}
    )
    await hass.async_block_till_done()
    assert "Failed to send daily notification" in caplog.text
    assert "Failed to send SMA cross notification" in caplog.text
