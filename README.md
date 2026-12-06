# inepro Metering — Home Assistant Custom Integration

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![GitHub Release](https://img.shields.io/github/v/release/Barracuda1984/ha-inepro-metering)](https://github.com/Barracuda1984/ha-inepro-metering/releases)
[![Validate](https://github.com/Barracuda1984/ha-inepro-metering/actions/workflows/validate.yml/badge.svg)](https://github.com/Barracuda1984/ha-inepro-metering/actions/workflows/validate.yml)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2025.9%2B-41BDF5.svg)](https://www.home-assistant.io/)
[![License](https://img.shields.io/github/license/Barracuda1984/ha-inepro-metering)](LICENSE)

Read your **inepro Metering** Modbus energy meter in Home Assistant, either through an **RS-485 to Ethernet/Wi-Fi gateway** or through a **USB/RS-485 adapter**. No ESP board, YAML or Node-RED needed.

- ⚡ Voltage, current, active / reactive / apparent power and power factor, both total and per phase
- 📈 Energy counters ready for the **Energy dashboard**: total, import and export, each split by **tariff T1/T2** and by phase
- 🕑 Active tariff sensor (T1/T2), driven by the meter's tariff input, e.g. from an HDO/ripple-control relay
- 🔌 Connects via **Modbus RTU over TCP** (transparent gateways), **Modbus TCP** or **Modbus RTU** on a serial port
- 🧙 UI setup and reconfiguration; the meter is identified by its serial number
- 🌍 English, Czech, German, Dutch and French
- 🩺 Downloadable diagnostics for bug and compatibility reports

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Barracuda1984&repository=ha-inepro-metering&category=integration)

> [!NOTE]
> Early version (0.x). It runs on a real PRO380-Mod behind a Protoss PE11 gateway (Modbus TCP) since November 2026; the serial connection is not tested on a real meter yet. Please compare the values with the meter display and [report](https://github.com/Barracuda1984/ha-inepro-metering/issues/new?template=meter_report.yml) any differences.

## Compatibility

| Meter | Status | Reported by |
|-------|--------|-------------|
| PRO380-Mod | 🚧 In testing: works over Modbus TCP (PE11), serial untested | [@Barracuda1984](https://github.com/Barracuda1984) |
| PRO380-S-Mod / PRO380-CT-Mod | ❓ Untested (same register map expected) | — |
| PRO1-Mod, PRO2-Mod, PRO75-Mod | 🔜 Planned: need register map and a tester | — |

**Have a different inepro meter?** Please file a [meter report](https://github.com/Barracuda1984/ha-inepro-metering/issues/new?template=meter_report.yml) with the diagnostics file. Models can be added from the Modbus chapter of their manual.

## Hardware

The meter talks Modbus RTU over RS-485. Home Assistant can reach it in two ways.

### Option A: network gateway

```
PRO380-Mod ──RS-485 (A/B)── gateway (e.g. Protoss PE11) ──LAN── Home Assistant
```

![PRO380-Mod with a Protoss PE11 gateway on the DIN rail](docs/images/pro380-pe11.jpg)

Tested gateway: **Protoss PE11** in "Modbus TCP to RTU" mode (choose **Modbus TCP** in the integration). USR-TCP232, Waveshare RS485-to-ETH and Elfin EW11 work the same way.

**Gateway settings:**
- **Serial port:** must match the meter. The PRO380-Mod factory default is **9600 baud, 8E1** (even parity). Check the meter's display menu.
- **Mode:** TCP server, usually port **502**.
- **Protocol:** transparent / "None" means **Modbus RTU over TCP** in this integration. If the gateway is set to "Modbus TCP to RTU" conversion, choose **Modbus TCP**. If you pick the wrong one, the setup form notices that the meter does not answer, tries the other protocol and keeps the one that works.

### Option B: USB/RS-485 adapter

```
PRO380-Mod ──RS-485 (A/B)── USB adapter (FTDI, CH340, Waveshare…) ──USB── Home Assistant host
```

> [!IMPORTANT]
> The serial connection is covered by the tests but **not yet tested on a real meter**. If you use it, please file a [meter report](https://github.com/Barracuda1984/ha-inepro-metering/issues/new?template=meter_report.yml), whether it works or not.

- The setup form lists the detected adapters. Prefer the `/dev/serial/by-id/…` path, which stays the same after a reboot, unlike `/dev/ttyUSB0`.
- Baud rate and parity must match the meter. The defaults are 9600 and Even (8E1). The meter supports 300–9600 baud; data and stop bits are fixed at 8 and 1.
- On Home Assistant Container, pass the device to the container (`--device /dev/ttyUSB0`).

### For both options

- **Bus sharing:** only one Modbus master may poll the meter at a time. Stop any old scripts or Node-RED flows reading the same meter.
- **Wiring:** A to A, B to B, on the meter's Modbus terminals **22/23**.
- **Termination resistor:** put a **120 Ω (0.25 W)** resistor across terminals 22 and 23 on the meter side. The inepro manual asks for it (appendix "PRO380-Mod", section A3.1), and the tested installation has it. On a longer bus, also terminate the other end (many gateways and USB adapters have a jumper or DIP switch for this).

## Installation

### HACS (recommended)

Click the button above, or in HACS go to ⋮ → **Custom repositories**, add `https://github.com/Barracuda1984/ha-inepro-metering` with category **Integration**, then install **inepro Metering** and restart Home Assistant.

### Manual

Copy `custom_components/inepro_metering` into your `config/custom_components/` folder and restart Home Assistant.

## Configuration

**Settings → Devices & services → Add integration → inepro Metering**, then choose **Network** or **Serial**.

| Field | Default | Connection | Description |
|-------|---------|------------|-------------|
| Meter model | PRO380-Mod | both | |
| Modbus address | 1 | both | Modbus ID of the meter (meter display) |
| Host | — | network | IP address or host name of the gateway |
| Port | 502 | network | TCP port of the gateway |
| Protocol | Modbus RTU over TCP | network | Use Modbus TCP when the gateway converts protocols; the other one is tried automatically if the meter does not answer |
| Serial port | first detected | serial | Detected adapter or a typed path |
| Baud rate | 9600 | serial | Must match the meter (300–9600) |
| Parity | Even | serial | Must match the meter |

The integration reads the meter's serial number during setup. Adding the same meter twice is rejected. To change the settings later, use **⋮ → Reconfigure** on the integration. Reconfigure can also switch a meter between network and serial.

The integration polls the meter every 10 seconds, using two Modbus requests per poll.

## Entities

Entity IDs are derived from the device name, e.g. `sensor.pro380_mod_<serial>_power`.

### Enabled by default

| Entity | Unit | Register |
|--------|------|----------|
| Voltage L1 / L2 / L3 | V | 0x5002–0x5006 |
| Frequency | Hz | 0x5008 |
| Current L1 / L2 / L3 | A | 0x500C–0x5010 |
| Power, Power L1 / L2 / L3 | W (meter: kW) | 0x5012–0x5018 |
| Power factor | — | 0x502A |
| Total energy, T1, T2 | kWh | 0x6000–0x6004 |
| Energy import, T1, T2 | kWh | 0x600C–0x6010 |
| Energy export, T1, T2 | kWh | 0x6018–0x601C |
| Tariff | T1 / T2 | 0x6048 |
| Resettable energy counter | kWh | 0x6049 |
| Reset resettable energy counter (button) | — | writes 0 to 0x6049 |

The resettable counter is called "resettable day counter" in the register list, but it only resets when you press the button (or reset it on the meter), so out of the box it shows about the lifetime total. Reset it to measure, for example, one heating season. The billing registers (total, T1/T2, import/export) are not affected.

### Disabled by default (enable on the entity page)

- **Reactive and apparent power:** total and per phase.
- **Power factor:** per phase.
- **Energy counters:** per phase, for total, import and export.
- **Reactive energy:** total, import and export, each with T1/T2 and per phase.
- **Meter settings:** Modbus address and baud rate.

### Energy dashboard

Under **Grid consumption**, add **Energy import T1** and **Energy import T2**. Each tariff can then have its own price. Add **Energy export** under **Return to grid** if you have production behind the meter.

## Dashboard

Example dashboards are in [`homeassistant/`](homeassistant/) in English, Czech and Dutch. They use only built-in cards:

- **Now:** a power gauge, the active tariff, power factor, frequency and the resettable counter.
- **Phases:** voltage, current and power for L1, L2 and L3.
- **History:** power of the last 24 hours (total and per phase) and the tariff timeline, which shows when the ripple-control (HDO) signal switched.
- **Daily consumption** split into T1 and T2 for the last 14 days.
- **Meter readings** with a reset button for the resettable counter (asks for confirmation).

### Installation

1. In the dashboard file, replace `12345678` with your meter's serial number (**Settings → Devices → PRO380-Mod …**).
2. **Settings → Dashboards → Add dashboard → New dashboard from scratch**, give it a name and open it.
3. ✏️ **Edit dashboard** → ⋮ → **Raw configuration editor**, replace everything with the file's content and **Save**.

To add it to an existing dashboard instead, append the view (the item starting with `- title:`) to that dashboard's `views:` list.

### Entity IDs

Home Assistant builds entity IDs from the device name and the entity names in the **server language at the time the meter was added**. Pick the file that matches that language. If you assigned the device to an area while adding it, the IDs may also start with the area, e.g. `sensor.living_room_pro380_mod_…`. Check **Settings → Entities** when a card shows "Entity not available".

## Diagnostics

Device page → ⋮ → **Download diagnostics**. The download contains the meter info block and the last polled values. The host and serial number are redacted.

Debug logging:

```yaml
logger:
  default: warning
  logs:
    custom_components.inepro_metering: debug
    pymodbus: debug
```

## Known limitations

- The only write is the counter reset. Meter settings (Modbus ID, baud rate, S0 output, CT ratio) cannot be changed from HA.
- Each config entry has its own connection. Several meters on one serial bus would share the port, which is not supported yet. Meters behind a gateway each open their own TCP connection, which most gateways accept.
- The poll interval is fixed at 10 s.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements_test.txt "pymodbus>=3.10.0,<4"
pytest --cov
```

### Local Home Assistant with a simulated meter

```bash
scripts/setup              # once: .venv-dev with Home Assistant
scripts/simulator.py       # terminal 1: simulated PRO380-Mod on 127.0.0.1:5020
scripts/develop            # terminal 2: Home Assistant on http://localhost:8123
```

Add the integration with **Network**, host `127.0.0.1`, port `5020` and **Modbus RTU over TCP** (start the simulator with `--framer tcp` to test Modbus TCP). The simulated meter has serial number `99990001`, a fluctuating load on three phases, growing energy counters and a tariff that switches every 5 minutes (`--tariff-period`). Reads outside the documented register ranges get an exception response, like on the real meter.

## Credits

- Register map: inepro Metering *PRO380 user manual* (Modbus chapter), verified with an earlier standalone script ([pro380-modbus-meter-mqtt-influx](https://github.com/Barracuda1984/pro380-modbus-meter-mqtt-influx)).
- Cross-checked against the YAML Modbus configuration [CiniBN/HA-Inepro-PRO380-Mod](https://github.com/CiniBN/HA-Inepro-PRO380-Mod), which a user runs on a real meter over a serial port. All 16 of its registers match this integration's addresses, data types and units.
- Not affiliated with or endorsed by inepro Metering B.V.

## License

[MIT License](LICENSE)
