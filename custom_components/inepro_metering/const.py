"""Constants and register maps for the inepro Metering integration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

DOMAIN: Final = "inepro_metering"
MANUFACTURER: Final = "inepro Metering"

CONF_BAUDRATE: Final = "baudrate"
CONF_CONNECTION: Final = "connection"
CONF_FRAMER: Final = "framer"
CONF_HOST: Final = "host"  # same value as homeassistant.const.CONF_HOST
CONF_MODEL: Final = "model"
CONF_PARITY: Final = "parity"
CONF_PORT: Final = "port"  # same value as homeassistant.const.CONF_PORT
CONF_SERIAL_PORT: Final = "serial_port"
CONF_SLAVE_ID: Final = "slave_id"

# How Home Assistant reaches the meter
CONNECTION_NETWORK: Final = "network"  # RS-485 → Ethernet/Wi-Fi gateway
CONNECTION_SERIAL: Final = "serial"  # USB/RS-485 adapter on the HA host

FRAMER_RTU_OVER_TCP: Final = "rtu_over_tcp"
FRAMER_TCP: Final = "tcp"
FRAMERS: Final = [FRAMER_RTU_OVER_TCP, FRAMER_TCP]

DEFAULT_PORT: Final = 502
DEFAULT_SLAVE_ID: Final = 1
DEFAULT_FRAMER: Final = FRAMER_RTU_OVER_TCP

# Serial line — PRO380-Mod factory default is 9600 baud, 8E1. Baud rate and
# parity can be changed on the meter; data and stop bits cannot.
BAUDRATES: Final = [300, 600, 1200, 2400, 4800, 9600]
PARITIES: Final = ["even", "none", "odd"]
# pymodbus / pyserial parity letters
PARITY_TO_SERIAL: Final[dict[str, str]] = {"even": "E", "none": "N", "odd": "O"}
DEFAULT_BAUDRATE: Final = 9600
DEFAULT_PARITY: Final = "even"
SERIAL_BYTESIZE: Final = 8
SERIAL_STOPBITS: Final = 1
DEFAULT_SCAN_INTERVAL: Final = 10  # seconds
DEFAULT_TIMEOUT: Final = 3  # seconds

# Maximum number of registers in one FC03 request (Modbus limit is 125)
MAX_READ_COUNT: Final = 100
# Unused registers read along instead of starting a new request. Only for
# skipped values inside the documented map, never to bridge separate ranges.
MAX_READ_GAP: Final = 2

# ---------------------------------------------------------------------------
# Register value types
# ---------------------------------------------------------------------------
# All PRO-series measurement registers are IEEE 754 float32, big-endian,
# high word first (two holding registers per value, read with FC03).

TYPE_FLOAT32: Final = "float32"
TYPE_UINT16: Final = "uint16"
TYPE_HEX32: Final = "hex32"  # two registers shown as 8 hex digits (serial number)


@dataclass(frozen=True)
class Register:
    """One value in the meter's register map."""

    key: str
    address: int
    data_type: str = TYPE_FLOAT32

    @property
    def count(self) -> int:
        """Number of 16-bit registers this value occupies."""
        return 1 if self.data_type == TYPE_UINT16 else 2


# ---------------------------------------------------------------------------
# PRO380-Mod (3-phase, direct or CT) — user manual V2.18, chapter "Modbus"
# ---------------------------------------------------------------------------

PRO380_INFO_REGISTERS: Final[tuple[Register, ...]] = (
    Register("serial_number", 0x4000, TYPE_HEX32),
    Register("meter_code", 0x4002, TYPE_UINT16),
    Register("modbus_id", 0x4003, TYPE_UINT16),
    Register("baud_rate", 0x4004, TYPE_UINT16),
    Register("protocol_version", 0x4005),
    Register("software_version", 0x4007),
    Register("hardware_version", 0x4009),
)

PRO380_POLL_REGISTERS: Final[tuple[Register, ...]] = (
    # Instantaneous values (0x5000 block). 0x5000 (voltage) and 0x500A
    # (current) are PRO1 only, so the PRO380 map leaves them out.
    Register("voltage_l1", 0x5002),
    Register("voltage_l2", 0x5004),
    Register("voltage_l3", 0x5006),
    Register("frequency", 0x5008),
    Register("current_l1", 0x500C),
    Register("current_l2", 0x500E),
    Register("current_l3", 0x5010),
    Register("active_power", 0x5012),
    Register("active_power_l1", 0x5014),
    Register("active_power_l2", 0x5016),
    Register("active_power_l3", 0x5018),
    Register("reactive_power", 0x501A),
    Register("reactive_power_l1", 0x501C),
    Register("reactive_power_l2", 0x501E),
    Register("reactive_power_l3", 0x5020),
    Register("apparent_power", 0x5022),
    Register("apparent_power_l1", 0x5024),
    Register("apparent_power_l2", 0x5026),
    Register("apparent_power_l3", 0x5028),
    Register("power_factor", 0x502A),
    Register("power_factor_l1", 0x502C),
    Register("power_factor_l2", 0x502E),
    Register("power_factor_l3", 0x5030),
    # Energy counters (0x6000 block)
    Register("total_active_energy", 0x6000),
    Register("total_active_energy_t1", 0x6002),
    Register("total_active_energy_t2", 0x6004),
    Register("total_active_energy_l1", 0x6006),
    Register("total_active_energy_l2", 0x6008),
    Register("total_active_energy_l3", 0x600A),
    Register("import_active_energy", 0x600C),
    Register("import_active_energy_t1", 0x600E),
    Register("import_active_energy_t2", 0x6010),
    Register("import_active_energy_l1", 0x6012),
    Register("import_active_energy_l2", 0x6014),
    Register("import_active_energy_l3", 0x6016),
    Register("export_active_energy", 0x6018),
    Register("export_active_energy_t1", 0x601A),
    Register("export_active_energy_t2", 0x601C),
    Register("export_active_energy_l1", 0x601E),
    Register("export_active_energy_l2", 0x6020),
    Register("export_active_energy_l3", 0x6022),
    Register("total_reactive_energy", 0x6024),
    Register("total_reactive_energy_t1", 0x6026),
    Register("total_reactive_energy_t2", 0x6028),
    Register("total_reactive_energy_l1", 0x602A),
    Register("total_reactive_energy_l2", 0x602C),
    Register("total_reactive_energy_l3", 0x602E),
    Register("import_reactive_energy", 0x6030),
    Register("import_reactive_energy_t1", 0x6032),
    Register("import_reactive_energy_t2", 0x6034),
    Register("import_reactive_energy_l1", 0x6036),
    Register("import_reactive_energy_l2", 0x6038),
    Register("import_reactive_energy_l3", 0x603A),
    Register("export_reactive_energy", 0x603C),
    Register("export_reactive_energy_t1", 0x603E),
    Register("export_reactive_energy_t2", 0x6040),
    Register("export_reactive_energy_l1", 0x6042),
    Register("export_reactive_energy_l2", 0x6044),
    Register("export_reactive_energy_l3", 0x6046),
    Register("tariff", 0x6048, TYPE_UINT16),
    Register("resettable_energy", 0x6049),  # "resettable day counter", kWh
)

# Register 0x6048: active tariff. 11/12 mean "T1/T2, not saved" (set by a
# Modbus write that is not stored in the meter's memory).
TARIFF_OPTIONS: Final = ["t1", "t2"]
TARIFF_MAP: Final[dict[int, str]] = {1: "t1", 2: "t2", 11: "t1", 12: "t2"}


@dataclass(frozen=True)
class MeterModel:
    """A supported meter model and its register map."""

    key: str
    name: str
    phases: int
    info_registers: tuple[Register, ...]
    poll_registers: tuple[Register, ...]
    # Register read in the config flow to verify the connection
    probe_register: int
    # Float register zeroed by FC16 to reset the resettable energy counter
    reset_register: int | None = None


MODEL_PRO380: Final = MeterModel(
    key="pro380",
    name="PRO380-Mod",
    phases=3,
    info_registers=PRO380_INFO_REGISTERS,
    poll_registers=PRO380_POLL_REGISTERS,
    probe_register=0x4000,
    reset_register=0x6049,
)

MODELS: Final[dict[str, MeterModel]] = {m.key: m for m in (MODEL_PRO380,)}
DEFAULT_MODEL: Final = MODEL_PRO380.key
