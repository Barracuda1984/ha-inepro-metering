"""Modbus access to an inepro meter: batched reads and value decoding.

Kept free of Home Assistant imports (CONF_HOST/CONF_PORT are re-declared
in const.py) so it can be shared by the config flow
and the coordinator and tested in isolation.
"""
from __future__ import annotations

import asyncio
import logging
import math
import struct
from collections.abc import Iterable, Mapping
from typing import Any

from pymodbus.client import (
    AsyncModbusSerialClient,
    AsyncModbusTcpClient,
    ModbusBaseClient,
)
from pymodbus.exceptions import ModbusException
from pymodbus.framer import FramerType

from .const import (
    CONF_BAUDRATE,
    CONF_CONNECTION,
    CONF_FRAMER,
    CONF_HOST,
    CONF_PARITY,
    CONF_PORT,
    CONF_SERIAL_PORT,
    CONF_SLAVE_ID,
    CONNECTION_NETWORK,
    CONNECTION_SERIAL,
    DEFAULT_TIMEOUT,
    FRAMER_RTU_OVER_TCP,
    MAX_READ_COUNT,
    MAX_READ_GAP,
    PARITY_TO_SERIAL,
    SERIAL_BYTESIZE,
    SERIAL_STOPBITS,
    TYPE_FLOAT32,
    TYPE_HEX32,
    TYPE_UINT16,
    MeterModel,
    Register,
)

_LOGGER = logging.getLogger(__name__)


def build_blocks(registers: Iterable[Register]) -> list[tuple[int, int, list[Register]]]:
    """Group registers into read blocks.

    Returns ``(start_address, count, registers)`` tuples. A gap of up to
    MAX_READ_GAP registers is read along and ignored, which saves a request
    when the map skips a value (PRO380: 0x500A, PRO1 only). A larger gap, or a
    block that would exceed MAX_READ_COUNT, starts a new block, so the meter is
    not asked for addresses far outside its map.
    """
    blocks: list[tuple[int, int, list[Register]]] = []
    for reg in sorted(registers, key=lambda r: r.address):
        if blocks:
            start, count, regs = blocks[-1]
            gap = reg.address - (start + count)
            new_count = reg.address + reg.count - start
            if 0 <= gap <= MAX_READ_GAP and new_count <= MAX_READ_COUNT:
                blocks[-1] = (start, new_count, [*regs, reg])
                continue
        blocks.append((reg.address, reg.count, [reg]))
    return blocks


def decode(reg: Register, words: list[int]) -> Any:
    """Decode the raw 16-bit words of one register value."""
    if reg.data_type == TYPE_UINT16:
        return words[0]
    if reg.data_type == TYPE_HEX32:
        return f"{words[0]:04X}{words[1]:04X}"
    if reg.data_type == TYPE_FLOAT32:
        value = struct.unpack(">f", struct.pack(">HH", words[0], words[1]))[0]
        if math.isnan(value) or math.isinf(value):
            return None
        # float32 holds ~7 significant digits; drop the binary noise
        # (0.805 would otherwise become 0.80500000715)
        return float(f"{value:.7g}")
    raise ValueError(f"Unknown data type {reg.data_type}")


def create_modbus_client(data: Mapping[str, Any]) -> ModbusBaseClient:
    """Build the pymodbus client for a config entry's connection settings."""
    if data.get(CONF_CONNECTION, CONNECTION_NETWORK) == CONNECTION_SERIAL:
        return AsyncModbusSerialClient(
            data[CONF_SERIAL_PORT],
            framer=FramerType.RTU,
            baudrate=data[CONF_BAUDRATE],
            bytesize=SERIAL_BYTESIZE,
            parity=PARITY_TO_SERIAL[data[CONF_PARITY]],
            stopbits=SERIAL_STOPBITS,
            timeout=DEFAULT_TIMEOUT,
            retries=1,
        )
    return AsyncModbusTcpClient(
        data[CONF_HOST],
        port=data[CONF_PORT],
        framer=(
            FramerType.RTU
            if data[CONF_FRAMER] == FRAMER_RTU_OVER_TCP
            else FramerType.SOCKET
        ),
        timeout=DEFAULT_TIMEOUT,
        retries=1,
    )


def describe_connection(data: Mapping[str, Any]) -> str:
    """Human-readable connection target for logs and errors."""
    if data.get(CONF_CONNECTION, CONNECTION_NETWORK) == CONNECTION_SERIAL:
        return data[CONF_SERIAL_PORT]
    return f"{data[CONF_HOST]}:{data[CONF_PORT]}"


class MeterClient:
    """Persistent Modbus connection to one meter.

    A lock serialises all requests: the RS-485 bus (directly or behind an
    RTU over TCP gateway) cannot handle interleaved requests. On any error the
    connection is closed so the next request reconnects.
    """

    def __init__(self, data: Mapping[str, Any], model: MeterModel) -> None:
        """Initialise the client from config entry data (does not connect yet)."""
        self.target = describe_connection(data)
        self.slave_id = data[CONF_SLAVE_ID]
        self.model = model
        self._lock = asyncio.Lock()
        self._client = create_modbus_client(data)
        self._poll_blocks = build_blocks(model.poll_registers)
        self._info_blocks = build_blocks(model.info_registers)

    def close(self) -> None:
        """Close the connection."""
        self._client.close()

    async def _ensure_connected(self) -> None:
        if not self._client.connected:
            _LOGGER.debug("Connecting to %s", self.target)
            if not await self._client.connect():
                raise ModbusException(f"Cannot connect to {self.target}")

    async def _read_blocks(
        self, blocks: list[tuple[int, int, list[Register]]]
    ) -> dict[str, Any]:
        data: dict[str, Any] = {}
        async with self._lock:
            try:
                await self._ensure_connected()
                for start, count, regs in blocks:
                    result = await self._client.read_holding_registers(
                        address=start, count=count, device_id=self.slave_id
                    )
                    if result.isError():
                        raise ModbusException(
                            f"Error response reading 0x{start:04X} (+{count}): {result}"
                        )
                    words = result.registers
                    for reg in regs:
                        offset = reg.address - start
                        data[reg.key] = decode(reg, words[offset : offset + reg.count])
            except Exception:
                self._client.close()
                raise
        return data

    async def write_registers(self, address: int, values: list[int]) -> None:
        """Write holding registers with FC16 (the meter accepts few writes)."""
        async with self._lock:
            try:
                await self._ensure_connected()
                result = await self._client.write_registers(
                    address=address, values=values, device_id=self.slave_id
                )
                if result.isError():
                    raise ModbusException(
                        f"Error response writing 0x{address:04X}: {result}"
                    )
            except Exception:
                self._client.close()
                raise

    async def reset_energy_counter(self) -> None:
        """Zero the resettable energy counter (float 0.0 = two zero words)."""
        if self.model.reset_register is None:
            raise ModbusException(f"{self.model.name} has no resettable counter")
        await self.write_registers(self.model.reset_register, [0, 0])

    async def read_info(self) -> dict[str, Any]:
        """Read the meter information block (serial number, versions, settings)."""
        return await self._read_blocks(self._info_blocks)

    async def read_values(self) -> dict[str, Any]:
        """Read all measured values."""
        return await self._read_blocks(self._poll_blocks)
