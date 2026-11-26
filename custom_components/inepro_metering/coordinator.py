"""DataUpdateCoordinator for inepro Metering."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_FRAMER,
    CONF_MODEL,
    CONF_SLAVE_ID,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MANUFACTURER,
    MODELS,
)
from .meter import MeterClient

_LOGGER = logging.getLogger(__name__)

type IneproConfigEntry = ConfigEntry[IneproCoordinator]


def _version(value: float | None) -> str | None:
    """Format a float version register (e.g. 1.18) as a string."""
    return None if value is None else f"{value:.2f}"


class IneproCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls one inepro meter and exposes the decoded values as a flat dict."""

    config_entry: IneproConfigEntry

    def __init__(self, hass: HomeAssistant, entry: IneproConfigEntry) -> None:
        """Initialise the coordinator."""
        self.model = MODELS[entry.data[CONF_MODEL]]
        self.client = MeterClient(
            host=entry.data[CONF_HOST],
            port=entry.data[CONF_PORT],
            slave_id=entry.data[CONF_SLAVE_ID],
            framer=entry.data[CONF_FRAMER],
            model=self.model,
        )
        self.info: dict[str, Any] = {}
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )

    async def _async_setup(self) -> None:
        """Read the meter information block once, before the first poll."""
        try:
            self.info = await self.client.read_info()
        except Exception as err:
            raise UpdateFailed(f"Cannot read meter information: {err}") from err
        _LOGGER.debug("Meter info: %s", self.info)

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await self.client.read_values()
        except Exception as err:
            raise UpdateFailed(f"Error reading meter: {err}") from err

    async def async_shutdown(self) -> None:
        """Close the Modbus connection on unload."""
        await super().async_shutdown()
        self.client.close()

    @property
    def serial_number(self) -> str:
        """Serial number; falls back to the config entry unique ID."""
        return self.info.get("serial_number") or self.config_entry.unique_id or ""

    @property
    def device_info(self) -> DeviceInfo:
        """Device registry entry for the meter."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.serial_number)},
            name=f"{self.model.name} {self.serial_number}",
            manufacturer=MANUFACTURER,
            model=self.model.name,
            serial_number=self.serial_number,
            sw_version=_version(self.info.get("software_version")),
            hw_version=_version(self.info.get("hardware_version")),
        )
