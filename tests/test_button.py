"""Tests for the reset button."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pymodbus.exceptions import ModbusException
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

BUTTON = "button.pro380_mod_21123456_reset_resettable_energy_counter"
SENSOR = "sensor.pro380_mod_21123456_resettable_energy_counter"


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _press(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: BUTTON}, blocking=True
    )
    await hass.async_block_till_done()


async def test_reset_counter(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    await _setup(hass, config_entry)
    assert hass.states.get(SENSOR).state == "3.25"

    await _press(hass)

    mock_modbus_client.write_registers.assert_awaited_once_with(
        address=0x6049, values=[0, 0], device_id=1
    )
    assert hass.states.get(SENSOR).state == "0.0"


@pytest.mark.parametrize("failure", ["exception", "error_response"])
async def test_reset_counter_fails(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_modbus_client: MagicMock,
    failure: str,
) -> None:
    await _setup(hass, config_entry)
    if failure == "exception":
        mock_modbus_client.write_registers.side_effect = ModbusException("timeout")
    else:
        response = MagicMock()
        response.isError.return_value = True
        mock_modbus_client.write_registers.side_effect = None
        mock_modbus_client.write_registers.return_value = response

    with pytest.raises(HomeAssistantError, match="Resetting the energy counter failed"):
        await _press(hass)
    assert mock_modbus_client.close.called
    assert hass.states.get(SENSOR).state == "3.25"
