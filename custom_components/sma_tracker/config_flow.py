"""Config flow for the SMA Tracker (Yahoo Finance) integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TimeSelector

from .const import (
    CONF_CROSS_NOTIFICATION_ENABLED,
    CONF_NAME,
    CONF_NOTIFICATION_MINIMAL,
    CONF_NOTIFICATION_SERVICE,
    CONF_NOTIFICATION_TIME,
    CONF_SCAN_INTERVAL,
    CONF_SMA_PERIOD,
    CONF_SUMMARY_ENABLED,
    CONF_SYMBOL,
    DEFAULT_NOTIFICATION_MINIMAL,
    DEFAULT_NOTIFICATION_SERVICE,
    DEFAULT_NOTIFICATION_TIME,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SMA_PERIOD,
    DOMAIN,
)
from .coordinator import (
    SmaTrackerConfigEntry,
    SmaTrackerError,
    async_fetch_sma_data,
)
from .helpers import notification_switch

_LOGGER = logging.getLogger(__name__)


async def _async_validate(
    flow: config_entries.ConfigFlow | config_entries.OptionsFlow,
    symbol: str,
    sma_period: int,
) -> dict[str, str]:
    """Fetch the symbol once and return the form errors, if any."""
    try:
        await async_fetch_sma_data(async_get_clientsession(flow.hass), symbol, sma_period)
    except SmaTrackerError as err:
        field = CONF_SMA_PERIOD if err.translation_key == "not_enough_data" else CONF_SYMBOL
        if err.translation_key in ("cannot_connect", "invalid_response"):
            return {"base": "cannot_connect"}
        return {field: err.translation_key}
    except Exception:
        _LOGGER.exception("Unexpected error while checking %s", symbol)
        return {"base": "unknown"}
    return {}


class SmaTrackerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the initial setup of one SMA tracker (one symbol)."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            symbol = user_input[CONF_SYMBOL].strip().upper()
            sma_period = user_input[CONF_SMA_PERIOD]

            await self.async_set_unique_id(f"{symbol}_{sma_period}")
            self._abort_if_unique_id_configured()

            errors = await _async_validate(self, symbol, sma_period)

        if user_input is not None and not errors:
            notification_time = user_input.get(CONF_NOTIFICATION_TIME, DEFAULT_NOTIFICATION_TIME)

            return self.async_create_entry(
                title=user_input.get(CONF_NAME) or symbol,
                data={
                    CONF_SYMBOL: symbol,
                    CONF_NAME: user_input.get(CONF_NAME, ""),
                    CONF_SMA_PERIOD: sma_period,
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    CONF_SUMMARY_ENABLED: user_input.get(CONF_SUMMARY_ENABLED, False),
                    CONF_CROSS_NOTIFICATION_ENABLED: user_input.get(
                        CONF_CROSS_NOTIFICATION_ENABLED, False
                    ),
                    CONF_NOTIFICATION_TIME: notification_time,
                    CONF_NOTIFICATION_SERVICE: user_input.get(
                        CONF_NOTIFICATION_SERVICE, DEFAULT_NOTIFICATION_SERVICE
                    ).strip(),
                    CONF_NOTIFICATION_MINIMAL: user_input.get(
                        CONF_NOTIFICATION_MINIMAL, DEFAULT_NOTIFICATION_MINIMAL
                    ),
                },
            )

        data_schema = vol.Schema(
            {
                vol.Required(CONF_SYMBOL): str,
                vol.Optional(CONF_NAME, default=""): str,
                vol.Required(CONF_SMA_PERIOD, default=DEFAULT_SMA_PERIOD): vol.All(
                    vol.Coerce(int), vol.Range(min=2, max=500)
                ),
                vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
                    vol.Coerce(int), vol.Range(min=5, max=1440)
                ),
                vol.Optional(CONF_SUMMARY_ENABLED, default=False): bool,
                vol.Optional(CONF_CROSS_NOTIFICATION_ENABLED, default=False): bool,
                vol.Optional(
                    CONF_NOTIFICATION_TIME, default=DEFAULT_NOTIFICATION_TIME
                ): TimeSelector(),
                vol.Optional(
                    CONF_NOTIFICATION_SERVICE,
                    default=DEFAULT_NOTIFICATION_SERVICE,
                ): str,
                vol.Optional(
                    CONF_NOTIFICATION_MINIMAL, default=DEFAULT_NOTIFICATION_MINIMAL
                ): bool,
            }
        )

        return self.async_show_form(
            step_id="user",
            # Keep what the user entered when the form is shown again with an error.
            data_schema=self.add_suggested_values_to_schema(data_schema, user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: SmaTrackerConfigEntry,
    ) -> SmaTrackerOptionsFlow:
        """Return the options flow."""
        return SmaTrackerOptionsFlow()


class SmaTrackerOptionsFlow(config_entries.OptionsFlowWithReload):
    """Allow changing the display name, SMA period, update interval and notifications after setup.

    Home Assistant reloads the entry once the new options are saved. An update
    listener would already reload on the title change below and could set the
    entry up with the old options.
    """

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle the options flow."""
        errors: dict[str, str] = {}

        if user_input is not None:
            symbol = self.config_entry.data[CONF_SYMBOL]
            unique_id = f"{symbol}_{user_input[CONF_SMA_PERIOD]}"
            existing_entry = self.hass.config_entries.async_entry_for_domain_unique_id(
                DOMAIN, unique_id
            )
            if existing_entry and existing_entry.entry_id != self.config_entry.entry_id:
                errors[CONF_SMA_PERIOD] = "already_configured"
            elif user_input[CONF_SMA_PERIOD] != self.config_entry.options.get(
                CONF_SMA_PERIOD, self.config_entry.data[CONF_SMA_PERIOD]
            ):
                # A longer period can need more history than the symbol has.
                errors = await _async_validate(self, symbol, user_input[CONF_SMA_PERIOD])
            if not errors:
                new_name = user_input.get(CONF_NAME, "").strip()
                self.hass.config_entries.async_update_entry(
                    self.config_entry, title=new_name or symbol, unique_id=unique_id
                )
                return self.async_create_entry(title="", data=user_input)

        current_name = self.config_entry.options.get(
            CONF_NAME, self.config_entry.data.get(CONF_NAME, "")
        )
        current_sma_period = self.config_entry.options.get(
            CONF_SMA_PERIOD, self.config_entry.data[CONF_SMA_PERIOD]
        )
        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL,
            self.config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )
        current_summary_enabled = notification_switch(self.config_entry, CONF_SUMMARY_ENABLED)
        current_cross_enabled = notification_switch(
            self.config_entry, CONF_CROSS_NOTIFICATION_ENABLED
        )
        current_notification_time = self.config_entry.options.get(
            CONF_NOTIFICATION_TIME,
            self.config_entry.data.get(CONF_NOTIFICATION_TIME, DEFAULT_NOTIFICATION_TIME),
        )
        current_notification_service = self.config_entry.options.get(
            CONF_NOTIFICATION_SERVICE,
            self.config_entry.data.get(
                CONF_NOTIFICATION_SERVICE, DEFAULT_NOTIFICATION_SERVICE
            ),
        )
        current_notification_minimal = self.config_entry.options.get(
            CONF_NOTIFICATION_MINIMAL,
            self.config_entry.data.get(
                CONF_NOTIFICATION_MINIMAL, DEFAULT_NOTIFICATION_MINIMAL
            ),
        )

        options_schema = vol.Schema(
            {
                vol.Optional(CONF_NAME, default=current_name): str,
                vol.Required(
                    CONF_SMA_PERIOD,
                    default=current_sma_period,
                ): vol.All(vol.Coerce(int), vol.Range(min=2, max=500)),
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=current_interval,
                ): vol.All(vol.Coerce(int), vol.Range(min=5, max=1440)),
                vol.Optional(
                    CONF_SUMMARY_ENABLED,
                    default=current_summary_enabled,
                ): bool,
                vol.Optional(
                    CONF_CROSS_NOTIFICATION_ENABLED,
                    default=current_cross_enabled,
                ): bool,
                vol.Optional(
                    CONF_NOTIFICATION_TIME,
                    default=current_notification_time,
                ): TimeSelector(),
                vol.Optional(
                    CONF_NOTIFICATION_SERVICE,
                    default=current_notification_service,
                ): str,
                vol.Optional(
                    CONF_NOTIFICATION_MINIMAL,
                    default=current_notification_minimal,
                ): bool,
            }
        )

        return self.async_show_form(
            step_id="init",
            # Keep what the user entered when the form is shown again with an error.
            data_schema=self.add_suggested_values_to_schema(options_schema, user_input),
            errors=errors,
        )
