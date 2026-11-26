# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Home Assistant custom integration for **inepro Metering** Modbus energy meters. Domain: `inepro_metering`. HACS-compatible, minimum HA **2025.9.0** (pymodbus ≥ 3.10). Read-only, sensors only.

The first supported model is the **PRO380-Mod**, reached through an RS-485→TCP gateway (developer setup: Protoss PE11, transparent mode). Transport is `AsyncModbusTcpClient` with `FramerType.RTU` ("RTU over TCP", default) or `FramerType.SOCKET` (Modbus TCP).

Sister project with the same conventions: `~/src/brinkflaircomponent` (ha-brink-flair).

## Architecture

- **`const.py`**: `Register` (key, address, data type) and `MeterModel` (name, phases, info/poll register tuples, probe register). `MODELS` maps the config key to the model. **New meters are added here as a new `MeterModel`**. Sensors are created only for keys present in the model's `poll_registers`.
- **`meter.py`**: `MeterClient`, which has no HA imports. It keeps a persistent connection with an `asyncio.Lock`, closes the connection on any error, and does FC03 reads only. `build_blocks()` groups contiguous registers into requests of at most `MAX_READ_COUNT` registers. `decode()` handles float32 big-endian (rounded to 7 significant digits; NaN/inf become None), uint16, and hex32 (serial number).
- **`coordinator.py`**: `IneproCoordinator`, stored as `entry.runtime_data`. `_async_setup` reads the info block (serial, versions) once. Each poll reads `poll_registers`. The device identifier and the entity unique IDs are built from the serial number.
- **`config_flow.py`**: user and reconfigure steps. The serial number is read from the meter and becomes the entry's unique ID. Reconfigure aborts with `wrong_meter` if the serial number changes.
- **`sensor.py`**: declarative `SensorEntityDescription`s with `translation_key` (`has_entity_name`). `_with_phases()` and `_energy_group()` generate the L1–L3 and T1/T2 variants. Per-phase energy, reactive values and average voltage are disabled by default.
- **`diagnostics.py`**: redacts host, serial number, title and unique ID.

## PRO380-Mod register map (FC03 holding registers)

| Range | Content | Type |
|-------|---------|------|
| 0x4000–0x400A | serial (hex32), meter code, Modbus ID, baud, protocol/SW/HW version | mixed |
| 0x5000–0x5031 | U, f, I, P (kW), Q (kvar), S (kVA), PF: total + L1–L3 | float32 |
| 0x6000–0x6047 | energy kWh/kvarh: total/forward(import)/reverse(export) × total/T1/T2/L1–L3 | float32 |
| 0x6048 | active tariff (1 = T1, 2 = T2) | uint16 |

Two poll requests: 0x5000 ×50, 0x6000 ×73. **Still to verify on the real meter:** units (kW vs W), tariff values and the format of the serial number.

## Strings

`strings.json` is the source of truth and must equal `translations/en.json`. `cs.json` is also maintained. `tests/test_translations.py` checks that every sensor `translation_key` and every selector option is translated.

## Tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt "pymodbus>=3.10.0,<4"
.venv/bin/pytest --cov
```

`tests/conftest.py` patches `meter.AsyncModbusTcpClient` with a fake meter that answers by register address (`DEFAULT_REGISTERS`, floats via `float_words()`). Unknown addresses read 0.

## Conventions

The conventions are the same as in ha-brink-flair:
- Conventional Commits, signed off (`git commit -s`).
- Default branch `master`.
- User-facing changes go to `[Unreleased]` in `CHANGELOG.md`.
- `manifest.json` keys: `domain`, `name`, then alphabetical.
- CI (`.github/workflows/validate.yml`) runs HACS (brands check satisfied by `brand/`), hassfest and pytest.
