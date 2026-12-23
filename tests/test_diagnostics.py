"""Tests for SMA Tracker diagnostics."""
from __future__ import annotations

from homeassistant.core import HomeAssistant

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sma_tracker.diagnostics import async_get_config_entry_diagnostics


async def test_diagnostics(
    hass: HomeAssistant, yahoo: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """Diagnostics hold the settings and the last data."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diagnostics["data"] == dict(config_entry.data)
    assert diagnostics["last_update_success"] is True
    assert diagnostics["coordinator_data"]["distance_pct"] == 10.0
