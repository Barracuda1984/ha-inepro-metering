"""Tests for setup, sensors, diagnostics and unload."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pymodbus.exceptions import ModbusException
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.inepro_metering.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import ENTRY_DATA, SERIAL, SERIAL_ENTRY_DATA


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_and_sensors(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    await _setup(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED

    (device,) = dr.async_entries_for_config_entry(
        dr.async_get(hass), config_entry.entry_id
    )
    assert ("inepro_metering", SERIAL) in device.identifiers
    assert device.model == "PRO380-Mod"
    assert device.manufacturer == "inepro Metering"
    assert device.sw_version == "1.18"

    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", "inepro_metering", f"{SERIAL}_active_power"
    )
    state = hass.states.get(entity_id)
    # native kW, suggested unit W
    assert float(state.state) == 805
    assert state.attributes["unit_of_measurement"] == "W"

    energy = er.async_get(hass).async_get_entity_id(
        "sensor", "inepro_metering", f"{SERIAL}_total_active_energy_t2"
    )
    state = hass.states.get(energy)
    assert round(float(state.state), 2) == 8345.17
    assert state.attributes["state_class"] == "total_increasing"

    tariff = er.async_get(hass).async_get_entity_id(
        "sensor", "inepro_metering", f"{SERIAL}_tariff"
    )
    assert hass.states.get(tariff).state == "t2"

    # Per-phase energy and reactive values are registered but disabled
    phase = er.async_get(hass).async_get(
        er.async_get(hass).async_get_entity_id(
            "sensor", "inepro_metering", f"{SERIAL}_import_active_energy_l1"
        )
    )
    assert phase.disabled_by is er.RegistryEntryDisabler.INTEGRATION


async def test_names_are_translated(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    await _setup(hass, config_entry)
    assert hass.states.get("sensor.pro380_mod_21123456_power_l1") is not None
    assert hass.states.get("sensor.pro380_mod_21123456_energy_import_t1") is not None


@pytest.mark.parametrize(("raw", "state"), [(1, "t1"), (2, "t2"), (11, "t1"), (12, "t2")])
async def test_tariff_values(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_modbus_client: MagicMock,
    raw: int,
    state: str,
) -> None:
    """1/2 and the "not saved" variants 11/12 map to T1/T2."""
    mock_modbus_client.registers[0x6048] = raw
    await _setup(hass, config_entry)
    assert hass.states.get("sensor.pro380_mod_21123456_tariff").state == state


async def test_pro1_only_registers_not_created(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    """Average voltage (0x5000) and total current (0x500A) exist only on PRO1."""
    await _setup(hass, config_entry)
    ids = hass.states.async_entity_ids("sensor")
    assert "sensor.pro380_mod_21123456_voltage" not in ids
    assert "sensor.pro380_mod_21123456_current" not in ids
    assert hass.states.get("sensor.pro380_mod_21123456_voltage_l1").state == "230.1"
    assert hass.states.get("sensor.pro380_mod_21123456_current_l1").state == "1.2"
    assert hass.states.get("sensor.pro380_mod_21123456_resettable_energy_counter").state == "3.25"


async def test_unknown_tariff(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    mock_modbus_client.registers[0x6048] = 7
    await _setup(hass, config_entry)
    assert hass.states.get("sensor.pro380_mod_21123456_tariff").state == "unknown"


async def test_setup_retry_when_meter_unreachable(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    mock_modbus_client.read_holding_registers.side_effect = ModbusException("timeout")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert mock_modbus_client.close.called


async def test_poll_error_marks_unavailable(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    await _setup(hass, config_entry)
    error = MagicMock()
    error.isError.return_value = True
    mock_modbus_client.read_holding_registers.side_effect = None
    mock_modbus_client.read_holding_registers.return_value = error
    await config_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.pro380_mod_21123456_power").state == "unavailable"


async def test_diagnostics_redacted(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    await _setup(hass, config_entry)
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    assert diag["entry"]["data"]["host"] == "**REDACTED**"
    assert diag["info"]["serial_number"] == "**REDACTED**"
    assert diag["model"] == "PRO380-Mod"
    assert diag["data"]["tariff"] == 2


async def test_unload(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED
    assert not mock_modbus_client.connected


async def test_setup_serial_entry(
    hass: HomeAssistant, mock_modbus_client: MagicMock, mock_client_classes
) -> None:
    entry = MockConfigEntry(
        domain="inepro_metering", data=SERIAL_ENTRY_DATA, unique_id=SERIAL
    )
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    tcp_cls, serial_cls = mock_client_classes
    assert serial_cls.called and not tcp_cls.called
    assert hass.states.get("sensor.pro380_mod_21123456_tariff").state == "t2"


async def test_phase_power_in_watts(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    """Per-phase power uses W like the total (not kW rounded to 0 decimals)."""
    await _setup(hass, config_entry)
    for entity_id, watts in (("power", 805), ("power_l1", 276), ("power_l3", 345)):
        state = hass.states.get(f"sensor.pro380_mod_21123456_{entity_id}")
        assert state.attributes["unit_of_measurement"] == "W"
        assert float(state.state) == pytest.approx(watts)


async def test_entry_from_first_version_without_connection_key(
    hass: HomeAssistant, mock_modbus_client: MagicMock, mock_client_classes
) -> None:
    """Entries created by the first version have no "connection" key: network."""
    data = {k: v for k, v in ENTRY_DATA.items() if k != "connection"}
    entry = MockConfigEntry(
        domain="inepro_metering", data=data, unique_id=SERIAL, title=f"PRO380-Mod {SERIAL}"
    )
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    tcp_cls, serial_cls = mock_client_classes
    assert tcp_cls.called and not serial_cls.called
