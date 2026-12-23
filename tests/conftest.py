"""Fixtures for SMA Tracker tests."""
from __future__ import annotations

from typing import Any

import pytest

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sma_tracker.const import (
    CONF_CROSS_NOTIFICATION_ENABLED,
    CONF_NAME,
    CONF_NOTIFICATION_MINIMAL,
    CONF_NOTIFICATION_SERVICE,
    CONF_NOTIFICATION_TIME,
    CONF_SCAN_INTERVAL,
    CONF_SMA_PERIOD,
    CONF_SUMMARY_ENABLED,
    CONF_SYMBOL,
    DOMAIN,
    YAHOO_CHART_URL,
)

SYMBOL = "^GDAXI"
URL = YAHOO_CHART_URL.format(symbol=SYMBOL)


def chart_payload(closes: list[float | None], price: float | None = None) -> dict[str, Any]:
    """Return a Yahoo chart answer with the given daily closes."""
    meta: dict[str, Any] = {"currency": "EUR"}
    if price is not None:
        meta["regularMarketPrice"] = price
    return {
        "chart": {
            "result": [{"meta": meta, "indicators": {"quote": [{"close": closes}]}}],
            "error": None,
        }
    }


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components."""


@pytest.fixture
def yahoo(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Answer with 10 closes of 100 and a price of 110 (+10 % above an SMA of 100)."""
    aioclient_mock.get(URL, json=chart_payload([100.0] * 10, price=110.0))
    return aioclient_mock


@pytest.fixture
def entry_data() -> dict[str, Any]:
    """Return the data of a tracker for the DAX with a 5-day SMA."""
    return {
        CONF_SYMBOL: SYMBOL,
        CONF_NAME: "DAX",
        CONF_SMA_PERIOD: 5,
        CONF_SCAN_INTERVAL: 60,
        CONF_SUMMARY_ENABLED: False,
        CONF_CROSS_NOTIFICATION_ENABLED: False,
        CONF_NOTIFICATION_TIME: "22:00",
        CONF_NOTIFICATION_SERVICE: "notify.test",
        CONF_NOTIFICATION_MINIMAL: False,
    }


@pytest.fixture
def config_entry(entry_data: dict[str, Any]) -> MockConfigEntry:
    """Return a config entry for the DAX tracker."""
    return MockConfigEntry(
        domain=DOMAIN, title="DAX", unique_id=f"{SYMBOL}_5", data=entry_data
    )
