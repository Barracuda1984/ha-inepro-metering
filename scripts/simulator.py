#!/usr/bin/env python3
"""Simulated PRO380-Mod for trying the integration without a real meter.

Serves the PRO380 register map (FC03 holding registers) over TCP, either as
Modbus RTU over TCP (like a transparent gateway, the default) or Modbus TCP.
Power values fluctuate, energy counters grow with the power, and the tariff
switches between T1 and T2 every few minutes.

    scripts/simulator.py                     # RTU over TCP on 127.0.0.1:5020
    scripts/simulator.py --framer tcp        # Modbus TCP
    scripts/simulator.py --tariff-period 60  # switch tariff every minute

In Home Assistant, add the integration with Network, host 127.0.0.1,
port 5020 and the matching protocol.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import math
import random
import struct
import time

from pymodbus.framer import FramerType
from pymodbus.server import StartAsyncTcpServer
from pymodbus.simulator import DataType, SimData, SimDevice

_LOGGER = logging.getLogger("pro380-sim")

SERIAL = (0x9999, 0x0001)  # shown as 99990001, so it is never mistaken for the real meter
UPDATE_INTERVAL = 2.0  # seconds

# Documented FC03 ranges of the PRO380 (register list V2.18). Reads outside
# them get an exception response, like on the real meter.
RANGES = ((0x4000, 0x4020), (0x5000, 0x5032), (0x6000, 0x604B))


def words(value: float) -> list[int]:
    """float32 big-endian, high word first (ABCD)."""
    return list(struct.unpack(">HH", struct.pack(">f", value)))


class Pro380:
    """State of the simulated meter."""

    def __init__(self, tariff_period: int) -> None:
        self.regs: dict[int, int] = {}
        self.tariff_period = tariff_period
        self.start = time.monotonic()
        self.last = self.start
        # Energy counters in kWh: [import, export] per phase, split by tariff
        self.imp = {(p, t): 1000.0 * (p + 1) + 400 * t for p in range(3) for t in range(2)}
        self.exp = {(p, t): 1.5 * (p + 1) for p in range(3) for t in range(2)}
        self.rimp = [50.0, 60.0, 70.0]
        self.rexp = [5.0, 6.0, 7.0]
        self.day = 2.5

    def set_words(self, address: int, values: list[int]) -> None:
        for offset, value in enumerate(values):
            self.regs[address + offset] = value

    def set_float(self, address: int, value: float) -> None:
        self.set_words(address, words(value))

    def set_info(self) -> None:
        self.set_words(0x4000, [*SERIAL, 0x0102, 1, 9600])
        self.set_float(0x4005, 1.0)  # protocol version
        self.set_float(0x4007, 1.18)  # software version
        self.set_float(0x4009, 1.03)  # hardware version

    def tariff(self, now: float) -> int:
        """1 = T1, 2 = T2, alternating every tariff_period seconds."""
        return 1 + int((now - self.start) // self.tariff_period) % 2

    def update(self) -> None:
        now = time.monotonic()
        hours = (now - self.last) / 3600
        self.last = now
        tariff = self.tariff(now)
        t = tariff - 1
        wave = math.sin((now - self.start) / 30)

        voltage = [230 + random.uniform(-2, 2) for _ in range(3)]
        # Phase L1 carries a slowly changing load, L3 exports a little at times
        power = [
            0.8 + 0.6 * wave + random.uniform(-0.05, 0.05),
            0.25 + random.uniform(-0.02, 0.02),
            -0.15 if wave > 0.7 else 0.35 + random.uniform(-0.03, 0.03),
        ]
        pf = [0.97, 0.92, 0.99]
        apparent = [abs(p) / f for p, f in zip(power, pf)]
        reactive = [math.sqrt(s * s - p * p) for s, p in zip(apparent, power)]
        current = [s * 1000 / u for s, u in zip(apparent, voltage)]

        for i in range(3):
            self.set_float(0x5002 + 2 * i, voltage[i])
            self.set_float(0x500C + 2 * i, current[i])
            self.set_float(0x5014 + 2 * i, power[i])
            self.set_float(0x501C + 2 * i, reactive[i])
            self.set_float(0x5024 + 2 * i, apparent[i])
            self.set_float(0x502C + 2 * i, pf[i])
        total_p, total_s = sum(power), sum(apparent)
        self.set_float(0x5008, 50 + random.uniform(-0.03, 0.03))
        self.set_float(0x5012, total_p)
        self.set_float(0x501A, sum(reactive))
        self.set_float(0x5022, total_s)
        self.set_float(0x502A, abs(total_p) / total_s if total_s else 1.0)

        for i in range(3):
            if power[i] >= 0:
                self.imp[i, t] += power[i] * hours
                self.day += power[i] * hours
            else:
                self.exp[i, t] += -power[i] * hours
            self.rimp[i] += reactive[i] * hours
        self.write_energy(tariff)

    def write_energy(self, tariff: int) -> None:
        def group(base: int, counters: dict[tuple[int, int], float]) -> list[float]:
            phase = [counters[p, 0] + counters[p, 1] for p in range(3)]
            t1 = sum(counters[p, 0] for p in range(3))
            t2 = sum(counters[p, 1] for p in range(3))
            values = [t1 + t2, t1, t2, *phase]
            for n, v in enumerate(values):
                self.set_float(base + 2 * n, v)
            return values

        imp = group(0x600C, self.imp)
        exp = group(0x6018, self.exp)
        for n in range(6):  # total = import + export
            self.set_float(0x6000 + 2 * n, imp[n] + exp[n])
        # Reactive energy: no tariff split in the simulation, all on T1
        rimp = [sum(self.rimp), sum(self.rimp), 0.0, *self.rimp]
        rexp = [sum(self.rexp), sum(self.rexp), 0.0, *self.rexp]
        for n in range(6):
            self.set_float(0x6030 + 2 * n, rimp[n])
            self.set_float(0x603C + 2 * n, rexp[n])
            self.set_float(0x6024 + 2 * n, rimp[n] + rexp[n])
        self.set_words(0x6048, [tariff])
        self.set_float(0x6049, self.day)


async def run(args: argparse.Namespace) -> None:
    meter = Pro380(args.tariff_period)
    meter.set_info()
    meter.update()

    async def updater() -> None:
        while True:
            await asyncio.sleep(UPDATE_INTERVAL)
            meter.update()

    task = asyncio.create_task(updater())
    framer = FramerType.RTU if args.framer == "rtu_over_tcp" else FramerType.SOCKET
    _LOGGER.info(
        "Simulated PRO380-Mod %04X%04X on %s:%d (%s), tariff switches every %d s",
        *SERIAL,
        args.host,
        args.port,
        args.framer,
        args.tariff_period,
    )
    async def on_access(
        function_code: int,
        start_address: int,
        address: int,
        count: int,
        current_registers: list[int],
        set_values: list[int] | list[bool] | None,
    ) -> None:
        """Answer reads from the meter state; a write to 0x6049 resets the counter."""
        if set_values is None:
            for reg in range(address, address + count):
                current_registers[reg - start_address] = meter.regs.get(reg, 0)
        elif function_code == 16 and address == 0x6049:
            _LOGGER.info("Resettable energy counter reset (was %.2f kWh)", meter.day)
            meter.day = 0.0
            meter.set_float(0x6049, 0.0)
        # Other writes are accepted and ignored

    device = SimDevice(
        id=0,  # answer any Modbus address
        simdata=[
            SimData(start, values=[0] * (end - start), datatype=DataType.REGISTERS)
            for start, end in RANGES
        ],
        action=on_access,
    )
    try:
        await StartAsyncTcpServer(
            context=device,
            address=(args.host, args.port),
            framer=framer,
        )
    finally:
        task.cancel()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5020)
    parser.add_argument("--framer", choices=["rtu_over_tcp", "tcp"], default="rtu_over_tcp")
    parser.add_argument("--tariff-period", type=int, default=300, help="seconds per tariff")
    parser.add_argument("--debug", action="store_true", help="log every Modbus frame")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
