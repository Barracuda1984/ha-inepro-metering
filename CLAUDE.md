# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Home Assistant custom integration for **inepro Metering** Modbus energy meters. Domain: `inepro_metering`. HACS-compatible, minimum HA **2025.9.0** (pymodbus ≥ 3.10). Sensors plus one button; the only Modbus write is the counter reset (FC16, 0x6049).

The first supported model is the **PRO380-Mod**. Two connection types are supported, selected by `CONF_CONNECTION` in the entry data:
- `network`: `AsyncModbusTcpClient` with `FramerType.RTU` ("RTU over TCP", the default) or `FramerType.SOCKET` (Modbus TCP). The developer's setup is a Protoss PE11 configured as a **Modbus TCP** gateway (RTU over TCP gets no response there).
- `serial`: `AsyncModbusSerialClient` with RTU framing over a USB/RS-485 adapter. Baud rate (300–9600) and parity come from the entry; bytesize 8 and stop bits 1 are fixed (the meter cannot change them).

Sister project with the same conventions: `~/src/brinkflaircomponent` (ha-brink-flair).

## Architecture

- **`const.py`**: `Register` (key, address, data type) and `MeterModel` (name, phases, info/poll register tuples, probe register). `MODELS` maps the config key to the model. **New meters are added here as a new `MeterModel`**. Sensors are created only for keys present in the model's `poll_registers`.
- **`meter.py`**: `create_modbus_client(data)` picks the transport. `MeterClient(data, model)`, which has no HA imports (`CONF_HOST` and `CONF_PORT` are re-declared in `const.py`). It keeps a persistent connection with an `asyncio.Lock`, closes the connection on any error, does FC03 reads, and `write_registers()` (FC16) is used only by `reset_energy_counter()` for `MeterModel.reset_register`. `build_blocks()` groups registers into requests of at most `MAX_READ_COUNT` registers, reading along gaps of up to `MAX_READ_GAP` registers (e.g. the skipped 0x500A). `decode()` handles float32 big-endian (rounded to 7 significant digits; NaN/inf become None), uint16, and hex32 (serial number).
- **`coordinator.py`**: `IneproCoordinator`, stored as `entry.runtime_data`. `_async_setup` reads the info block (serial, versions) once. Each poll reads `poll_registers`. The device identifier and the entity unique IDs are built from the serial number.
- **`config_flow.py`**: `user` and `reconfigure` are menus (network or serial), backed by the steps `network`, `serial`, `reconfigure_network` and `reconfigure_serial`, all handled by `_async_step_connection`. `_normalise()` keeps only the keys of the chosen connection type and converts the select strings to ints. `_list_serial_ports()` prefers `/dev/serial/by-id` paths and runs in the executor. For network connections `_read_info_detect_framer()` retries with the other framer when the chosen one gets no answer and stores the working one. The serial number is read from the meter and becomes the entry's unique ID. Reconfigure aborts with `wrong_meter` if the serial number changes.
- **`sensor.py`**: declarative `SensorEntityDescription`s with `translation_key` (`has_entity_name`). `_with_phases()` and `_energy_group()` generate the L1–L3 and T1/T2 variants. Per-phase energy and reactive values are disabled by default.
- **`button.py`**: `IneproResetButton` (CONFIG category) zeroes the resettable counter, then requests a refresh. Created only when the model has a `reset_register`.
- **`diagnostics.py`**: redacts host, serial number, title and unique ID.

## PRO380-Mod register map (FC03 holding registers)

| Range | Content | Type |
|-------|---------|------|
| 0x4000–0x400A | serial (hex32), meter code, Modbus ID, baud, protocol/SW/HW version | mixed |
| 0x5002–0x5031 | U L1–L3, f, I L1–L3, P (kW), Q (kvar), S (kVA), PF: total + L1–L3 | float32 |
| 0x6000–0x6047 | energy kWh/kvarh: total/forward(import)/reverse(export) × total/T1/T2/L1–L3 | float32 |
| 0x6048 | active tariff (1 = T1, 2 = T2; 11/12 = T1/T2 "not saved" after a Modbus write) | uint16 |
| 0x6049 | "resettable day counter", kWh: resets only from the buttons or a Modbus write, so on the real meter it reads ~ the lifetime total | float32 |

0x5000 (average voltage) and 0x500A (total current) are **PRO1 only** according to the official map, so the PRO380 model leaves them out. Two poll requests: 0x5002 ×48 (0x500A read along and ignored), 0x6000 ×75.

Source: inepro "PRO380 Modbus register list V2.18" (Appendix 3 of the user manual). The developer's manuals and their old polling script are in `manufact_docs/`, which is excluded locally via `.git/info/exclude` and must never be committed (the script contains credentials).

These 16 registers match CiniBN/HA-Inepro-PRO380-Mod (a YAML config used on a real meter over serial RTU) in address, float32 ABCD type and unit: 0x5002–0x5012, 0x501A, 0x5022, 0x502A, 0x600C, 0x6018, 0x6024, 0x6030, 0x603C. Their units confirm the meter sends kW, kvar, kVA, kWh and kvarh.

The official map confirms all addresses, types and units, including T1/T2, per-phase values, the tariff codes and the serial number (HEX, 2 registers). The developer's old script read 0x5000 ×50, 0x6000 ×60 and 0x6048 on the real meter over RTU over TCP and used L1–L3 voltage, total and per-phase power, 0x6000–0x6004 and 0x6018.

Verified on the real meter (2026-11-28, Modbus TCP via PE11): serial `0x4000` = last 8 digits of the 12-digit label, SW 2.18 / protocol 3.2 / HW 1.32, 0x500A reads 0 (PRO1 only), T1 + T2 = total and L1 + L2 + L3 = total, voltages read as whole volts that day but with one decimal in production (236.6 V on 2026-12-05), 0x6049 ≈ lifetime total (never reset), tariff reads 1.

Tariff verified on 2026-11-29: the HDO switch at 13:10 showed up as T2 → T1 at 13:10:16 (next poll), together with the meter's Tariff LED; from then on the T1 import counter grew and T2 stood still. T1 = high tariff, T2 = low tariff on the developer's installation, so the "T1 (high)" / "T2 (low)" labels fit.

Production checks for the 1.0.0 issue (#4), 2026-12-05: the tariff switches every day with the HDO schedule; the integration survived the HA 2026.12 update and restarts in both tariffs without an unavailable state; a gateway outage (PE11 powered off for 1 min 44 s) made the entities unavailable after 4 s and they recovered 1 s after port 502 came back. The serial connection will not be tested on a real meter (it would need rewiring of the developer's installation), so the README marks it as untested.

## Example dashboards

`homeassistant/dashboard_{en,cs,nl}.yaml` are generated by `scripts/dashboards.py` (run with `.venv/bin/python`) from the translation files, using HA's `slugify()` on "PRO380-Mod 12345678 <entity name>". Regenerate them whenever an entity name, key or translation changes; never edit them by hand.

## Strings

`strings.json` is the source of truth and must equal `translations/en.json`. `cs`, `de`, `nl` and `fr` are also maintained (same set as ha-brink-flair); add every new string to all five. `tests/test_translations.py` checks that every sensor `translation_key` and every selector option is translated, and that each language has exactly the English keys and keeps placeholders such as `{error}`.

## Tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt "pymodbus>=3.10.0,<4"
.venv/bin/pytest --cov
```

Run hassfest locally before pushing (CI runs it too): `docker run --rm -v "$PWD":/github/workspace ghcr.io/home-assistant/hassfest`. It rejects requirements that HA core already ships (e.g. `pyserial`) and translation keys that are not lowercase, which is why the parity options are `even`/`none`/`odd` and `meter.py` maps them to pyserial's letters.

Dev instance: `scripts/setup` creates `.venv-dev` (HA ≥ 2026.3 on the system Python 3.14, separate from the test `.venv`), `scripts/develop` runs HA on :8123 with `config/` (gitignored) and the integration symlinked into it, `scripts/simulator.py` serves a fake PRO380 on 127.0.0.1:5020 using the pymodbus `SimDevice` API (the old datastore classes are deprecated in 3.16). HA serves the integration's own `brand/` images through `/api/brands/integration/inepro_metering/…`.

`tests/conftest.py` patches both `meter.AsyncModbusTcpClient` and `meter.AsyncModbusSerialClient` (`mock_client_classes`) with one fake meter that answers by register address (`DEFAULT_REGISTERS`, floats via `float_words()`). Unknown addresses read 0.

## Conventions

The conventions are the same as in ha-brink-flair:
- Conventional Commits, signed off (`git commit -s`).
- Default branch `master`.
- User-facing changes go to `[Unreleased]` in `CHANGELOG.md`.
- `manifest.json` keys: `domain`, `name`, then alphabetical.
- CI (`.github/workflows/validate.yml`) runs HACS (brands check satisfied by `brand/`), hassfest and pytest (fails below 95 % coverage). Dependabot (`.github/dependabot.yml`) bumps the GitHub Actions weekly in one grouped PR.
