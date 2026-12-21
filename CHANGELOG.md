# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] — 2026-12-21

First stable release. Three weeks in production on a PRO380-Mod (SW 2.18) behind a Protoss PE11 gateway (Modbus TCP): daily ripple-control (HDO) tariff switching, Home Assistant updates and restarts in both tariffs, a gateway outage and the reconfigure flow, with T1/T2 matching the meter display.

> **Entity IDs and unique IDs are stable from this release on.** They will not be renamed; anything that has to change will be announced here first.

### Changed
- README: the PRO380-Mod is listed as working over Modbus TCP; the serial connection is marked as not tested on a real meter yet.
- Manifest: the integration is listed in the energy meter category.

## [0.1.0] — 2026-11-29

First release, tested on a PRO380-Mod (SW 2.18) behind a Protoss PE11 gateway (Modbus TCP).

> **Installed the snapshot from `master` before this release?** The average voltage and total current sensors are gone (those registers exist only on the PRO1); remove them under **Settings → Entities**. Per-phase power keeps the unit it was created with (kW); switch it to W in the entity settings if you like.

### Added
- Initial integration for the inepro **PRO380-Mod** over Modbus RTU over TCP, Modbus TCP, or Modbus RTU on a serial port (USB/RS-485 adapter).
- Config flow: choose network or serial connection; lists serial adapters (preferring `/dev/serial/by-id`); connection test and serial-number based unique ID; reconfigure flow, including switching between network and serial.
- Sensors: voltage and current per phase, frequency, active/reactive/apparent power, power factor (total and per phase), energy counters (total/import/export, T1/T2, per phase), reactive energy, resettable energy counter, active tariff.
- Button to reset the resettable energy counter (FC16 write to 0x6049); the billing registers are not touched.
- Config flow tries the other gateway protocol (RTU over TCP / Modbus TCP) when the meter does not answer, and stores the one that works.
- Example dashboards (English, Czech, Dutch) with built-in cards only: power, phases, tariff timeline, daily T1/T2 consumption and meter readings.
- Diagnostics download with host and serial number redacted.
- English, Czech, German, Dutch and French translations.
