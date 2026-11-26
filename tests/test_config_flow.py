"""Tests for the config flow."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pymodbus.exceptions import ModbusException
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.inepro_metering.const import DOMAIN

from .conftest import ENTRY_DATA, SERIAL


async def test_user_flow_creates_entry(
    hass: HomeAssistant, mock_modbus_client: MagicMock
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY_DATA)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"PRO380-Mod {SERIAL}"
    assert result["data"] == ENTRY_DATA
    assert result["result"].unique_id == SERIAL


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [(ModbusException("timeout"), "cannot_connect"), (RuntimeError, "unknown")],
)
async def test_user_flow_errors(
    hass: HomeAssistant, mock_modbus_client: MagicMock, side_effect, error
) -> None:
    mock_modbus_client.read_holding_registers.side_effect = side_effect
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY_DATA)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_user_flow_cannot_connect_socket(
    hass: HomeAssistant, mock_modbus_client: MagicMock
) -> None:
    mock_modbus_client.connect.side_effect = None
    mock_modbus_client.connect.return_value = False
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY_DATA)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_already_configured(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY_DATA)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**ENTRY_DATA, "host": "10.0.0.5"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data["host"] == "10.0.0.5"


async def test_reconfigure_wrong_meter(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    mock_modbus_client.registers[0x4000] = 0x9999
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY_DATA)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_meter"


async def test_reconfigure_cannot_connect(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    mock_modbus_client.read_holding_registers.side_effect = ModbusException("x")
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], ENTRY_DATA)
    assert result["errors"] == {"base": "cannot_connect"}
