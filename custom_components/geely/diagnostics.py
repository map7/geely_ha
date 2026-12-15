"""Diagnostics with every credential redacted, safe to attach to an issue."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL
from homeassistant.core import HomeAssistant

from . import GeelyConfigEntry
from .const import CONF_CERTS, CONF_IDFA, CONF_IDFV, CONF_TOKEN, CONF_USER_ID

TO_REDACT = {CONF_EMAIL, CONF_TOKEN, CONF_USER_ID, CONF_CERTS, CONF_IDFA, CONF_IDFV,
             "vin", "position", "unique_id", "title"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: GeelyConfigEntry
) -> dict[str, Any]:
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "vehicles": [
            async_redact_data({"vehicle": c.vehicle, "status": c.data}, TO_REDACT)
            for c in entry.runtime_data.coordinators.values()
        ],
    }
