"""Data update coordinator for the SMA Tracker integration."""
from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, YAHOO_CHART_URL, YAHOO_INTERVAL

_LOGGER = logging.getLogger(__name__)

_HEADERS = {
    # Yahoo's chart endpoint occasionally rejects requests without a
    # browser-like User-Agent header.
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}
_TIMEOUT = aiohttp.ClientTimeout(total=20)

type SmaTrackerConfigEntry = ConfigEntry[SmaTrackerCoordinator]


class SmaTrackerError(Exception):
    """Base error for fetching SMA data; translation_key names the message."""

    translation_key = "cannot_connect"

    def __init__(self, symbol: str, **placeholders: str) -> None:
        super().__init__(f"{self.translation_key} for '{symbol}': {placeholders}")
        self.placeholders = {"symbol": symbol, **placeholders}


class CannotConnect(SmaTrackerError):
    """Yahoo Finance could not be reached or answered with an error."""

    translation_key = "cannot_connect"


class InvalidSymbol(SmaTrackerError):
    """Yahoo Finance doesn't know the symbol."""

    translation_key = "invalid_symbol"


class InvalidResponse(SmaTrackerError):
    """Yahoo Finance answered with data in an unexpected format."""

    translation_key = "invalid_response"


class NotEnoughData(SmaTrackerError):
    """The symbol has fewer daily closes than the SMA period needs."""

    translation_key = "not_enough_data"


def _select_range(sma_period: int) -> str:
    """Pick a Yahoo Finance chart range with headroom for sma_period trading days.

    A 2-year range only yields ~500-507 valid trading days depending on the
    symbol's holiday calendar, which is razor-thin for periods approaching
    the configured max of 500. Scale the requested range up so there's
    always a comfortable buffer, regardless of symbol or period.
    """
    if sma_period <= 150:
        return "1y"
    if sma_period <= 400:
        return "2y"
    return "5y"


async def async_fetch_sma_data(
    session: aiohttp.ClientSession, symbol: str, sma_period: int
) -> dict[str, Any]:
    """Fetch daily closes for symbol and compute its distance to the SMA.

    Raises a SmaTrackerError subclass when no usable data can be had, so the
    config flow can test a symbol with the same code the coordinator uses.
    """
    params = {
        "range": _select_range(sma_period),
        "interval": YAHOO_INTERVAL,
        "includePrePost": "false",
    }
    try:
        async with session.get(
            YAHOO_CHART_URL.format(symbol=symbol),
            params=params,
            headers=_HEADERS,
            timeout=_TIMEOUT,
        ) as resp:
            if resp.status == 404:
                raise InvalidSymbol(symbol)
            if resp.status != 200:
                raise CannotConnect(symbol, error=f"HTTP {resp.status}")
            payload = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise CannotConnect(symbol, error=str(err) or type(err).__name__) from err

    try:
        result = payload["chart"]["result"][0]
        meta = result["meta"]
        closes = result["indicators"]["quote"][0].get("close") or []
    except (KeyError, IndexError, TypeError) as err:
        if isinstance(payload, dict) and (payload.get("chart") or {}).get("result") is None:
            # Yahoo answers unknown symbols with an empty result and an error.
            raise InvalidSymbol(symbol) from err
        raise InvalidResponse(symbol, error=repr(err)) from err

    closes = [c for c in closes if c is not None]
    if len(closes) < max(sma_period, 2):
        raise NotEnoughData(symbol, count=str(len(closes)), sma_period=str(sma_period))

    sma_window = closes[-sma_period:]
    sma_value = sum(sma_window) / len(sma_window)
    if sma_value == 0:
        raise InvalidResponse(symbol, error="SMA is 0")

    current_price = meta.get("regularMarketPrice")
    if current_price is None:
        current_price = closes[-1]

    distance_pct = ((current_price - sma_value) / sma_value) * 100

    return {
        "current_price": round(float(current_price), 4),
        "sma_value": round(float(sma_value), 4),
        "distance_pct": round(float(distance_pct), 2),
        "previous_close": round(float(closes[-2]), 4),
        "currency": meta.get("currency"),
        "symbol": symbol,
    }


class SmaTrackerCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetches Yahoo Finance data for one symbol and computes the SMA distance."""

    config_entry: SmaTrackerConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: SmaTrackerConfigEntry,
        symbol: str,
        sma_period: int,
        scan_interval_minutes: int,
    ) -> None:
        self.symbol = symbol
        self.sma_period = sma_period
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"sma_tracker_{symbol}",
            update_interval=timedelta(minutes=scan_interval_minutes),
        )

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await async_fetch_sma_data(
                async_get_clientsession(self.hass), self.symbol, self.sma_period
            )
        except SmaTrackerError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key=err.translation_key,
                translation_placeholders=err.placeholders,
            ) from err
