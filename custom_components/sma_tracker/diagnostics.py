"""Diagnostics support for the SMA Tracker integration."""
from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import SmaTrackerConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SmaTrackerConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry.

    Nothing in it is secret: the symbol, the settings and public market data.
    """
    coordinator = entry.runtime_data
    return {
        "data": dict(entry.data),
        "options": dict(entry.options),
        "sma_period": coordinator.sma_period,
        "update_interval": str(coordinator.update_interval),
        "last_update_success": coordinator.last_update_success,
        "last_exception": repr(coordinator.last_exception)
        if coordinator.last_exception
        else None,
        "coordinator_data": coordinator.data,
    }
