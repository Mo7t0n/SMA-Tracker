"""Sensor platform for the SMA Tracker integration."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ATTR_CURRENCY,
    ATTR_CURRENT_PRICE,
    ATTR_SMA_PERIOD,
    ATTR_SMA_VALUE,
    ATTR_SYMBOL,
    CONF_NAME,
    CONF_SYMBOL,
    DOMAIN,
)
from .coordinator import SmaTrackerConfigEntry, SmaTrackerCoordinator

# The coordinator does all fetching, so entity updates need no limit.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SmaTrackerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the SMA Tracker sensor from a config entry."""
    sensor = SmaTrackerSensor(entry.runtime_data, entry)

    # Changing the SMA period creates a new sensor; drop the one for the old period.
    entity_registry = er.async_get(hass)
    for entity_entry in er.async_entries_for_config_entry(entity_registry, entry.entry_id):
        if entity_entry.unique_id != sensor.unique_id:
            entity_registry.async_remove(entity_entry.entity_id)

    async_add_entities([sensor])


class SmaTrackerSensor(CoordinatorEntity[SmaTrackerCoordinator], SensorEntity):
    """Represents the percentage distance between price and SMA for one symbol.

    The icon follows the same thresholds as the notifications (see icons.json).
    """

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_translation_key = "distance"

    def __init__(self, coordinator: SmaTrackerCoordinator, entry: SmaTrackerConfigEntry) -> None:
        super().__init__(coordinator)
        symbol = entry.data[CONF_SYMBOL]
        sma_period = coordinator.sma_period
        display_name = entry.options.get(CONF_NAME, entry.data.get(CONF_NAME)) or symbol

        self._attr_unique_id = f"{DOMAIN}_{symbol}_{sma_period}"
        self._attr_translation_placeholders = {"sma_period": str(sma_period)}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=display_name,
            manufacturer="Yahoo Finance",
            model=symbol,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"https://finance.yahoo.com/quote/{symbol}",
        )

    @property
    def native_value(self) -> float | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data["distance_pct"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self.coordinator.data is None:
            return {}
        data = self.coordinator.data
        return {
            ATTR_CURRENT_PRICE: data["current_price"],
            ATTR_SMA_VALUE: data["sma_value"],
            ATTR_SYMBOL: data["symbol"],
            ATTR_SMA_PERIOD: self.coordinator.sma_period,
            ATTR_CURRENCY: data.get("currency"),
        }
