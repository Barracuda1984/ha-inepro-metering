# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Initial integration for the inepro **PRO380-Mod** over Modbus RTU over TCP, Modbus TCP, or Modbus RTU on a serial port (USB/RS-485 adapter).
- Config flow: choose network or serial connection; lists serial adapters (preferring `/dev/serial/by-id`); connection test and serial-number based unique ID; reconfigure flow, including switching between network and serial.
- Sensors: voltage and current per phase, frequency, active/reactive/apparent power, power factor (total and per phase), energy counters (total/import/export, T1/T2, per phase), reactive energy, resettable energy counter, active tariff.
- Diagnostics download with host and serial number redacted.
- English and Czech translations.
