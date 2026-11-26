"""Diagnostics support for inepro Metering.

Downloadable from the device page: connection settings, the meter
information block and the last polled values, for bug and compatibility
reports.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import IneproConfigEntry

TO_REDACT = {CONF_HOST, "serial_number", "title", "unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: IneproConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    return async_redact_data(
        {
            "entry": {
                "title": entry.title,
                "unique_id": entry.unique_id,
                "data": dict(entry.data),
            },
            "model": coordinator.model.name,
            "info": coordinator.info,
            "last_update_success": coordinator.last_update_success,
            "data": coordinator.data,
        },
        TO_REDACT,
    )
