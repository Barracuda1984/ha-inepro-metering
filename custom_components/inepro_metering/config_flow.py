"""Config flow for inepro Metering."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from pymodbus.exceptions import ModbusException

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_FRAMER,
    CONF_MODEL,
    CONF_SLAVE_ID,
    DEFAULT_FRAMER,
    DEFAULT_MODEL,
    DEFAULT_PORT,
    DEFAULT_SLAVE_ID,
    DOMAIN,
    FRAMERS,
    MODELS,
)
from .meter import MeterClient

_LOGGER = logging.getLogger(__name__)


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_MODEL, default=defaults.get(CONF_MODEL, DEFAULT_MODEL)): (
                SelectSelector(
                    SelectSelectorConfig(
                        options=list(MODELS),
                        translation_key=CONF_MODEL,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )
            ),
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=65535)
            ),
            vol.Required(
                CONF_SLAVE_ID, default=defaults.get(CONF_SLAVE_ID, DEFAULT_SLAVE_ID)
            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=247)),
            vol.Required(
                CONF_FRAMER, default=defaults.get(CONF_FRAMER, DEFAULT_FRAMER)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=FRAMERS,
                    translation_key=CONF_FRAMER,
                    mode=SelectSelectorMode.LIST,
                )
            ),
        }
    )


async def _read_info(data: dict[str, Any]) -> dict[str, Any]:
    """Connect to the meter and read its information block."""
    client = MeterClient(
        host=data[CONF_HOST],
        port=data[CONF_PORT],
        slave_id=data[CONF_SLAVE_ID],
        framer=data[CONF_FRAMER],
        model=MODELS[data[CONF_MODEL]],
    )
    try:
        return await client.read_info()
    finally:
        client.close()


class IneproConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for inepro Metering."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the gateway address and Modbus settings."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await _read_info(user_input)
            except (ModbusException, OSError, TimeoutError):
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error reading meter")
                errors["base"] = "unknown"
            else:
                serial = info.get("serial_number")
                if not serial:
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(serial)
                    self._abort_if_unique_id_configured(updates=user_input)
                    model = MODELS[user_input[CONF_MODEL]]
                    return self.async_create_entry(
                        title=f"{model.name} {serial}", data=user_input
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=_schema(user_input or {}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the gateway address or Modbus settings of an existing meter."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await _read_info(user_input)
            except (ModbusException, OSError, TimeoutError):
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error reading meter")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info.get("serial_number"))
                self._abort_if_unique_id_mismatch(reason="wrong_meter")
                return self.async_update_reload_and_abort(entry, data=user_input)

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_schema(user_input or dict(entry.data)),
            errors=errors,
        )
