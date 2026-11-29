"""Config flow for inepro Metering.

The first step is a menu: the meter is reached either through an RS-485 →
Ethernet/Wi-Fi gateway (network) or a USB/RS-485 adapter on the Home
Assistant host (serial). Reconfigure offers the same choice, so a meter can
be moved from one connection type to the other.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import voluptuous as vol
from pymodbus.exceptions import ModbusException
from serial.tools import list_ports

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    BAUDRATES,
    CONF_BAUDRATE,
    CONF_CONNECTION,
    CONF_FRAMER,
    CONF_HOST,
    CONF_MODEL,
    CONF_PARITY,
    CONF_PORT,
    CONF_SERIAL_PORT,
    CONF_SLAVE_ID,
    CONNECTION_NETWORK,
    CONNECTION_SERIAL,
    DEFAULT_BAUDRATE,
    DEFAULT_FRAMER,
    DEFAULT_MODEL,
    DEFAULT_PARITY,
    DEFAULT_PORT,
    DEFAULT_SLAVE_ID,
    DOMAIN,
    FRAMERS,
    MODELS,
    PARITIES,
)
from .meter import MeterClient

_LOGGER = logging.getLogger(__name__)

# Keys that belong to each connection type; the others are dropped on save
NETWORK_KEYS = (CONF_HOST, CONF_PORT, CONF_FRAMER)
SERIAL_KEYS = (CONF_SERIAL_PORT, CONF_BAUDRATE, CONF_PARITY)


def _select(
    options: list[str] | list[SelectOptionDict],
    translation_key: str | None = None,
    *,
    mode: SelectSelectorMode = SelectSelectorMode.DROPDOWN,
    custom_value: bool = False,
) -> SelectSelector:
    config = SelectSelectorConfig(options=options, mode=mode, custom_value=custom_value)
    if translation_key:
        config["translation_key"] = translation_key
    return SelectSelector(config)


def _common_fields(defaults: dict[str, Any]) -> dict[Any, Any]:
    return {
        vol.Required(CONF_MODEL, default=defaults.get(CONF_MODEL, DEFAULT_MODEL)): _select(
            list(MODELS), CONF_MODEL
        ),
        vol.Required(
            CONF_SLAVE_ID, default=defaults.get(CONF_SLAVE_ID, DEFAULT_SLAVE_ID)
        ): NumberSelector(
            NumberSelectorConfig(min=1, max=247, step=1, mode=NumberSelectorMode.BOX)
        ),
    }


def _network_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            **_common_fields(defaults),
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                vol.Coerce(int), vol.Range(min=1, max=65535)
            ),
            vol.Required(
                CONF_FRAMER, default=defaults.get(CONF_FRAMER, DEFAULT_FRAMER)
            ): _select(FRAMERS, CONF_FRAMER, mode=SelectSelectorMode.LIST),
        }
    )


def _serial_schema(defaults: dict[str, Any], ports: list[SelectOptionDict]) -> vol.Schema:
    port_default = defaults.get(CONF_SERIAL_PORT) or (ports[0]["value"] if ports else "")
    return vol.Schema(
        {
            **_common_fields(defaults),
            # Detected ports are offered, but any path can be typed in
            vol.Required(CONF_SERIAL_PORT, default=port_default): _select(
                ports, custom_value=True
            ),
            vol.Required(
                CONF_BAUDRATE, default=str(defaults.get(CONF_BAUDRATE, DEFAULT_BAUDRATE))
            ): _select([str(b) for b in BAUDRATES]),
            vol.Required(
                CONF_PARITY, default=defaults.get(CONF_PARITY, DEFAULT_PARITY)
            ): _select(PARITIES, CONF_PARITY),
        }
    )


BY_ID_DIR = Path("/dev/serial/by-id")


def _list_serial_ports() -> list[SelectOptionDict]:
    """List serial ports, preferring stable /dev/serial/by-id paths (blocking)."""
    by_id: dict[str, str] = {}
    if BY_ID_DIR.is_dir():
        for link in BY_ID_DIR.iterdir():
            by_id[os.path.realpath(link)] = str(link)
    options: list[SelectOptionDict] = []
    for port in list_ports.comports():
        path = by_id.get(os.path.realpath(port.device), port.device)
        label = path
        if port.description and port.description != "n/a":
            label = f"{path} — {port.description}"
        options.append(SelectOptionDict(value=path, label=label))
    return options


def _normalise(connection: str, user_input: dict[str, Any]) -> dict[str, Any]:
    """Keep only the keys of the chosen connection type, with proper types."""
    data = {
        CONF_CONNECTION: connection,
        CONF_MODEL: user_input[CONF_MODEL],
        CONF_SLAVE_ID: int(user_input[CONF_SLAVE_ID]),  # the selector sends a float
    }
    if connection == CONNECTION_SERIAL:
        data.update(
            {
                CONF_SERIAL_PORT: user_input[CONF_SERIAL_PORT],
                CONF_BAUDRATE: int(user_input[CONF_BAUDRATE]),
                CONF_PARITY: user_input[CONF_PARITY],
            }
        )
    else:
        data.update({k: user_input[k] for k in NETWORK_KEYS})
    return data


async def _read_info(data: dict[str, Any]) -> dict[str, Any]:
    """Connect to the meter and read its information block."""
    client = MeterClient(data, MODELS[data[CONF_MODEL]])
    try:
        return await client.read_info()
    finally:
        client.close()


async def _read_info_detect_framer(
    data: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Read the information block; on a gateway, fall back to the other protocol.

    Gateways either pass RTU frames through (RTU over TCP) or convert Modbus
    TCP to RTU, and the wrong choice just gets no answer. Returns the data
    with the protocol that worked, so the entry stores the working one.
    """
    try:
        return data, await _read_info(data)
    except (ModbusException, OSError, TimeoutError) as err:
        if data[CONF_CONNECTION] != CONNECTION_NETWORK:
            raise
        first_error = err
    other = next(f for f in FRAMERS if f != data[CONF_FRAMER])
    alternative = {**data, CONF_FRAMER: other}
    try:
        info = await _read_info(alternative)
    except (ModbusException, OSError, TimeoutError):
        raise first_error from None
    _LOGGER.info(
        "No answer with protocol %s, but %s works; using %s",
        data[CONF_FRAMER],
        other,
        other,
    )
    return alternative, info


class IneproConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for inepro Metering."""

    VERSION = 1

    # ------------------------------------------------------------------
    # New meter
    # ------------------------------------------------------------------

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask how the meter is connected."""
        return self.async_show_menu(
            step_id="user", menu_options=[CONNECTION_NETWORK, CONNECTION_SERIAL]
        )

    async def async_step_network(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Meter behind an RS-485 → TCP gateway."""
        return await self._async_step_connection(CONNECTION_NETWORK, user_input)

    async def async_step_serial(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Meter on a USB/RS-485 adapter."""
        return await self._async_step_connection(CONNECTION_SERIAL, user_input)

    # ------------------------------------------------------------------
    # Reconfigure
    # ------------------------------------------------------------------

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask how the meter is connected now."""
        return self.async_show_menu(
            step_id="reconfigure",
            menu_options=["reconfigure_network", "reconfigure_serial"],
        )

    async def async_step_reconfigure_network(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconfigure for a network gateway."""
        return await self._async_step_connection(
            CONNECTION_NETWORK, user_input, reconfigure=True
        )

    async def async_step_reconfigure_serial(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Reconfigure for a serial adapter."""
        return await self._async_step_connection(
            CONNECTION_SERIAL, user_input, reconfigure=True
        )

    # ------------------------------------------------------------------
    # Shared form handling
    # ------------------------------------------------------------------

    async def _async_step_connection(
        self,
        connection: str,
        user_input: dict[str, Any] | None,
        *,
        reconfigure: bool = False,
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        # Separate hints: a gateway needs host/port, a serial line port/baud/wiring
        cannot_connect = (
            "cannot_connect_serial" if connection == CONNECTION_SERIAL else "cannot_connect"
        )
        if user_input is not None:
            data = _normalise(connection, user_input)
            try:
                data, info = await _read_info_detect_framer(data)
            except (ModbusException, OSError, TimeoutError):
                errors["base"] = cannot_connect
            except Exception:
                _LOGGER.exception("Unexpected error reading meter")
                errors["base"] = "unknown"
            else:
                serial_number = info.get("serial_number")
                if not serial_number:
                    errors["base"] = cannot_connect
                elif reconfigure:
                    await self.async_set_unique_id(serial_number)
                    self._abort_if_unique_id_mismatch(reason="wrong_meter")
                    return self.async_update_reload_and_abort(
                        self._get_reconfigure_entry(), data=data
                    )
                else:
                    await self.async_set_unique_id(serial_number)
                    self._abort_if_unique_id_configured(updates=data)
                    model = MODELS[data[CONF_MODEL]]
                    return self.async_create_entry(
                        title=f"{model.name} {serial_number}", data=data
                    )

        defaults = user_input or (
            dict(self._get_reconfigure_entry().data) if reconfigure else {}
        )
        if connection == CONNECTION_SERIAL:
            ports = await self.hass.async_add_executor_job(_list_serial_ports)
            schema = _serial_schema(defaults, ports)
        else:
            schema = _network_schema(defaults)

        step_id = f"reconfigure_{connection}" if reconfigure else connection
        return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)
