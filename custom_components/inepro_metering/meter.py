"""Modbus access to an inepro meter: batched reads and value decoding.

Kept free of Home Assistant imports so it can be shared by the config flow
and the coordinator and tested in isolation.
"""
from __future__ import annotations

import asyncio
import logging
import math
import struct
from collections.abc import Iterable
from typing import Any

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException
from pymodbus.framer import FramerType

from .const import (
    DEFAULT_TIMEOUT,
    FRAMER_RTU_OVER_TCP,
    MAX_READ_COUNT,
    TYPE_FLOAT32,
    TYPE_HEX32,
    TYPE_UINT16,
    MeterModel,
    Register,
)

_LOGGER = logging.getLogger(__name__)


def build_blocks(registers: Iterable[Register]) -> list[tuple[int, int, list[Register]]]:
    """Group registers into contiguous read blocks.

    Returns ``(start_address, count, registers)`` tuples. A new block starts at
    any gap in the address range or when a block would exceed MAX_READ_COUNT,
    so the meter is never asked for addresses outside its map.
    """
    blocks: list[tuple[int, int, list[Register]]] = []
    for reg in sorted(registers, key=lambda r: r.address):
        if blocks:
            start, count, regs = blocks[-1]
            if reg.address == start + count and count + reg.count <= MAX_READ_COUNT:
                blocks[-1] = (start, count + reg.count, [*regs, reg])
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


class MeterClient:
    """Persistent Modbus connection to one meter.

    A lock serialises all requests: RTU over TCP gateways forward frames to a
    single RS-485 bus and cannot handle interleaved requests. On any error the
    connection is closed so the next request reconnects.
    """

    def __init__(
        self,
        host: str,
        port: int,
        slave_id: int,
        framer: str,
        model: MeterModel,
    ) -> None:
        """Initialise the client (does not connect yet)."""
        self.host = host
        self.port = port
        self.slave_id = slave_id
        self.model = model
        self._lock = asyncio.Lock()
        self._client = AsyncModbusTcpClient(
            host,
            port=port,
            framer=FramerType.RTU if framer == FRAMER_RTU_OVER_TCP else FramerType.SOCKET,
            timeout=DEFAULT_TIMEOUT,
            retries=1,
        )
        self._poll_blocks = build_blocks(model.poll_registers)
        self._info_blocks = build_blocks(model.info_registers)

    def close(self) -> None:
        """Close the connection."""
        self._client.close()

    async def _ensure_connected(self) -> None:
        if not self._client.connected:
            _LOGGER.debug("Connecting to %s:%s", self.host, self.port)
            if not await self._client.connect():
                raise ModbusException(f"Cannot connect to {self.host}:{self.port}")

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

    async def read_info(self) -> dict[str, Any]:
        """Read the meter information block (serial number, versions, settings)."""
        return await self._read_blocks(self._info_blocks)

    async def read_values(self) -> dict[str, Any]:
        """Read all measured values."""
        return await self._read_blocks(self._poll_blocks)
