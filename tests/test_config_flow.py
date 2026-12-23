"""Tests for the SMA Tracker config and options flow."""
from __future__ import annotations

import aiohttp
import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sma_tracker.const import (
    CONF_NAME,
    CONF_SCAN_INTERVAL,
    CONF_SMA_PERIOD,
    CONF_SUMMARY_ENABLED,
    CONF_SYMBOL,
    DOMAIN,
)

from .conftest import SYMBOL, URL, chart_payload

USER_INPUT = {
    CONF_SYMBOL: " ^gdaxi ",
    CONF_NAME: "DAX",
    CONF_SMA_PERIOD: 5,
    CONF_SCAN_INTERVAL: 60,
}


async def test_user_flow(hass: HomeAssistant, yahoo: AiohttpClientMocker) -> None:
    """A valid symbol creates an entry with the normalized symbol."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "DAX"
    assert result["data"][CONF_SYMBOL] == SYMBOL
    assert result["data"][CONF_SUMMARY_ENABLED] is False
    assert result["result"].unique_id == f"{SYMBOL}_5"


@pytest.mark.parametrize(
    ("mock_kwargs", "errors"),
    [
        ({"status": 404}, {CONF_SYMBOL: "invalid_symbol"}),
        ({"json": {"chart": {"result": None, "error": {}}}}, {CONF_SYMBOL: "invalid_symbol"}),
        ({"status": 500}, {"base": "cannot_connect"}),
        ({"exc": aiohttp.ClientError()}, {"base": "cannot_connect"}),
        ({"exc": TimeoutError()}, {"base": "cannot_connect"}),
        ({"json": {"chart": {"result": [{}]}}}, {"base": "cannot_connect"}),
        ({"json": chart_payload([100.0] * 3)}, {CONF_SMA_PERIOD: "not_enough_data"}),
        ({"exc": RuntimeError()}, {"base": "unknown"}),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_kwargs: dict,
    errors: dict[str, str],
) -> None:
    """Errors keep the form open, and it recovers once the symbol works."""
    aioclient_mock.get(URL, **mock_kwargs)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors

    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, json=chart_payload([100.0] * 10, price=110.0))
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_already_configured(
    hass: HomeAssistant, yahoo: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """The same symbol and period can't be added twice."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def _options_input(hass: HomeAssistant, entry: MockConfigEntry, **changes) -> dict:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    user_input = {
        CONF_NAME: "DAX",
        CONF_SMA_PERIOD: 5,
        CONF_SCAN_INTERVAL: 60,
        **changes,
    }
    return await hass.config_entries.options.async_configure(result["flow_id"], user_input)


async def test_options_flow(
    hass: HomeAssistant, yahoo: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """New options are saved, the title and unique ID follow them, the entry reloads."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await _options_input(hass, config_entry, **{CONF_NAME: "Dax 40", CONF_SMA_PERIOD: 8})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options[CONF_SMA_PERIOD] == 8
    assert config_entry.title == "Dax 40"
    assert config_entry.unique_id == f"{SYMBOL}_8"
    assert config_entry.runtime_data.sma_period == 8


async def test_options_flow_not_enough_data(
    hass: HomeAssistant, yahoo: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """A period longer than the history is refused."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await _options_input(hass, config_entry, **{CONF_SMA_PERIOD: 50})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_SMA_PERIOD: "not_enough_data"}


async def test_options_flow_already_configured(
    hass: HomeAssistant, yahoo: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """A period another entry of the same symbol already uses is refused."""
    other = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"{SYMBOL}_8",
        data={**config_entry.data, CONF_SMA_PERIOD: 8},
    )
    other.add_to_hass(hass)
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await _options_input(hass, config_entry, **{CONF_SMA_PERIOD: 8})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_SMA_PERIOD: "already_configured"}
