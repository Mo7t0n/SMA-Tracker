"""Helpers shared by the SMA Tracker setup and config flow."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry

from .const import CONF_NOTIFICATION_ENABLED


def notification_switch(entry: ConfigEntry, key: str) -> bool:
    """Return whether the notification behind key is on for entry.

    Options win over the setup data. An entry that doesn't have the switch
    yet falls back to the former combined notification switch, so it keeps
    its behaviour after the update.
    """
    for source in (entry.options, entry.data):
        if key in source:
            return bool(source[key])
    for source in (entry.options, entry.data):
        if CONF_NOTIFICATION_ENABLED in source:
            return bool(source[CONF_NOTIFICATION_ENABLED])
    return False
