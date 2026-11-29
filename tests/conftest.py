"""Shared fixtures for inepro Metering tests."""
from __future__ import annotations

import struct
from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.inepro_metering.const import (
    CONF_BAUDRATE,
    CONF_CONNECTION,
    CONF_PARITY,
    CONF_SERIAL_PORT,
    CONNECTION_NETWORK,
    CONNECTION_SERIAL,
    CONF_FRAMER,
    CONF_MODEL,
    CONF_SLAVE_ID,
    DOMAIN,
    FRAMER_RTU_OVER_TCP,
)

SERIAL = "21123456"

ENTRY_DATA: dict[str, Any] = {
    CONF_CONNECTION: CONNECTION_NETWORK,
    CONF_MODEL: "pro380",
    "host": "192.168.3.75",
    "port": 502,
    CONF_SLAVE_ID: 1,
    CONF_FRAMER: FRAMER_RTU_OVER_TCP,
}

SERIAL_ENTRY_DATA: dict[str, Any] = {
    CONF_CONNECTION: CONNECTION_SERIAL,
    CONF_MODEL: "pro380",
    CONF_SLAVE_ID: 1,
    CONF_SERIAL_PORT: "/dev/ttyUSB0",
    CONF_BAUDRATE: 9600,
    CONF_PARITY: "even",
}


def float_words(value: float) -> tuple[int, int]:
    """Encode a float as two big-endian 16-bit registers (high word first)."""
    return struct.unpack(">HH", struct.pack(">f", value))


def _floats(values: dict[int, float]) -> dict[int, int]:
    regs: dict[int, int] = {}
    for address, value in values.items():
        regs[address], regs[address + 1] = float_words(value)
    return regs


# Raw holding registers of a PRO380-Mod
DEFAULT_REGISTERS: dict[int, int] = {
    0x4000: 0x2112, 0x4001: 0x3456,  # serial 21123456
    0x4002: 0x0102, 0x4003: 1, 0x4004: 9600,
    **_floats({0x4005: 1.0, 0x4007: 1.18, 0x4009: 1.03}),
    **_floats(
        {
            0x5002: 230.1, 0x5004: 231.2, 0x5006: 231.7,
            0x5008: 50.01,
            0x500C: 1.2, 0x500E: 0.8, 0x5010: 1.5,
            0x5012: 0.805, 0x5014: 0.276, 0x5016: 0.184, 0x5018: 0.345,
            0x502A: 0.98,
            0x6000: 12345.67, 0x6002: 4000.5, 0x6004: 8345.17,
            0x600C: 12300.0, 0x6018: 45.67,
        }
    ),
    0x6048: 2,  # T2
    **_floats({0x6049: 3.25}),  # resettable counter
}


def _result(values: list[int]) -> MagicMock:
    result = MagicMock()
    result.isError.return_value = False
    result.registers = values
    return result


def make_fake_client(
    client: MagicMock | None = None, overrides: dict[int, int] | None = None
) -> MagicMock:
    """Configure a mock AsyncModbusTcpClient answering reads by address."""
    registers = {**DEFAULT_REGISTERS, **(overrides or {})}
    client = client if client is not None else MagicMock()
    client.connected = False

    async def fake_connect() -> bool:
        client.connected = True
        return True

    def fake_close() -> None:
        client.connected = False

    async def read_holding(address: int, count: int = 1, **_: Any) -> MagicMock:
        return _result([registers.get(a, 0) for a in range(address, address + count)])

    async def write_registers(address: int, values: list[int], **_: Any) -> MagicMock:
        for offset, value in enumerate(values):
            registers[address + offset] = value
        return _result([])

    client.connect = AsyncMock(side_effect=fake_connect)
    client.write_registers = AsyncMock(side_effect=write_registers)
    client.close = MagicMock(side_effect=fake_close)
    client.read_holding_registers = AsyncMock(side_effect=read_holding)
    client.registers = registers
    return client


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Allow Home Assistant to load the custom integration in every test."""


@pytest.fixture
def mock_client_classes() -> Generator[tuple[MagicMock, MagicMock]]:
    """Patch both pymodbus client classes; both return the same fake meter."""
    with (
        patch(
            "custom_components.inepro_metering.meter.AsyncModbusTcpClient", autospec=True
        ) as tcp_cls,
        patch(
            "custom_components.inepro_metering.meter.AsyncModbusSerialClient",
            autospec=True,
        ) as serial_cls,
    ):
        serial_cls.return_value = tcp_cls.return_value
        yield tcp_cls, serial_cls


@pytest.fixture
def mock_modbus_client(mock_client_classes: tuple[MagicMock, MagicMock]) -> MagicMock:
    """A fake PRO380-Mod behind whichever transport the entry uses."""
    return make_fake_client(client=mock_client_classes[0].return_value)


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return a config entry for the fake meter."""
    return MockConfigEntry(
        domain=DOMAIN, data=ENTRY_DATA, unique_id=SERIAL, title=f"PRO380-Mod {SERIAL}"
    )
