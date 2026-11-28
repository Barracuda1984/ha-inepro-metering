"""Tests for the config flow."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pymodbus.exceptions import ModbusException
from pymodbus.framer import FramerType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.inepro_metering import config_flow
from custom_components.inepro_metering.const import DOMAIN

from .conftest import ENTRY_DATA, SERIAL, SERIAL_ENTRY_DATA


def _form_input(data: dict[str, Any]) -> dict[str, Any]:
    """Config entry data → what the form submits (selectors send strings)."""
    form = {k: v for k, v in data.items() if k != "connection"}
    for key in ("baudrate",):
        if key in form:
            form[key] = str(form[key])
    return form


@pytest.fixture(autouse=True)
def no_serial_ports() -> None:
    with patch.object(config_flow.list_ports, "comports", return_value=[]):
        yield


async def _start(hass: HomeAssistant, step: str) -> dict[str, Any]:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["network", "serial"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": step}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == step
    return result


async def test_network_flow_creates_entry(
    hass: HomeAssistant, mock_modbus_client: MagicMock, mock_client_classes
) -> None:
    result = await _start(hass, "network")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(ENTRY_DATA)
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"PRO380-Mod {SERIAL}"
    assert result["data"] == ENTRY_DATA
    assert result["result"].unique_id == SERIAL
    tcp_cls, serial_cls = mock_client_classes
    assert tcp_cls.called and not serial_cls.called


async def test_serial_flow_creates_entry(
    hass: HomeAssistant, mock_modbus_client: MagicMock, mock_client_classes
) -> None:
    result = await _start(hass, "serial")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(SERIAL_ENTRY_DATA)
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == SERIAL_ENTRY_DATA  # ints restored, no network keys
    _, serial_cls = mock_client_classes
    args, kwargs = serial_cls.call_args
    assert args == ("/dev/ttyUSB0",)
    assert kwargs["baudrate"] == 9600
    assert kwargs["parity"] == "E"
    assert kwargs["stopbits"] == 1
    assert kwargs["bytesize"] == 8


def test_list_serial_ports_prefers_by_id(tmp_path) -> None:
    by_id = tmp_path / "by-id"
    by_id.mkdir()
    dev = tmp_path / "ttyUSB0"
    dev.touch()
    (by_id / "usb-FTDI_FT232R-if00-port0").symlink_to(dev)
    ports = [
        SimpleNamespace(device=str(dev), description="FT232R USB UART"),
        SimpleNamespace(device="/dev/ttyS0", description="n/a"),
    ]
    with (
        patch.object(config_flow, "BY_ID_DIR", by_id),
        patch.object(config_flow.list_ports, "comports", return_value=ports),
    ):
        options = config_flow._list_serial_ports()
    assert options == [
        {
            "value": str(by_id / "usb-FTDI_FT232R-if00-port0"),
            "label": f"{by_id / 'usb-FTDI_FT232R-if00-port0'} — FT232R USB UART",
        },
        {"value": "/dev/ttyS0", "label": "/dev/ttyS0"},
    ]


async def test_serial_form_offers_detected_port(
    hass: HomeAssistant, mock_modbus_client: MagicMock
) -> None:
    with patch.object(
        config_flow,
        "_list_serial_ports",
        return_value=[{"value": "/dev/ttyACM0", "label": "/dev/ttyACM0"}],
    ):
        result = await _start(hass, "serial")
    schema = result["data_schema"].schema
    port_key = next(k for k in schema if k == "serial_port")
    assert port_key.default() == "/dev/ttyACM0"


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [(ModbusException("timeout"), "cannot_connect"), (RuntimeError, "unknown")],
)
async def test_flow_errors(
    hass: HomeAssistant, mock_modbus_client: MagicMock, side_effect, error
) -> None:
    mock_modbus_client.read_holding_registers.side_effect = side_effect
    result = await _start(hass, "network")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(ENTRY_DATA)
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


@pytest.mark.parametrize(("chosen", "working"), [("rtu_over_tcp", "tcp"), ("tcp", "rtu_over_tcp")])
async def test_flow_detects_gateway_protocol(
    hass: HomeAssistant, mock_modbus_client: MagicMock, chosen: str, working: str
) -> None:
    """A gateway that only speaks the other protocol is still added, with that one."""
    tried: list[str] = []

    async def read_info(data: dict[str, Any]) -> dict[str, Any]:
        tried.append(data["framer"])
        if data["framer"] != working:
            raise ModbusException("no response")
        return {"serial_number": SERIAL}

    with patch.object(config_flow, "_read_info", side_effect=read_info):
        result = await _start(hass, "network")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _form_input({**ENTRY_DATA, "framer": chosen})
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["framer"] == working
    assert tried == [chosen, working]


async def test_flow_protocol_detection_both_fail(
    hass: HomeAssistant, mock_modbus_client: MagicMock, mock_client_classes
) -> None:
    mock_modbus_client.read_holding_registers.side_effect = ModbusException("timeout")
    result = await _start(hass, "network")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(ENTRY_DATA)
    )
    assert result["errors"] == {"base": "cannot_connect"}
    # The chosen protocol first, then the other one
    tcp_cls, _ = mock_client_classes
    framers = [c.kwargs["framer"] for c in tcp_cls.call_args_list]
    assert framers == [FramerType.RTU, FramerType.SOCKET]


async def test_serial_flow_has_no_protocol_fallback(
    hass: HomeAssistant, mock_modbus_client: MagicMock, mock_client_classes
) -> None:
    mock_modbus_client.read_holding_registers.side_effect = ModbusException("timeout")
    result = await _start(hass, "serial")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(SERIAL_ENTRY_DATA)
    )
    assert result["errors"] == {"base": "cannot_connect_serial"}
    _, serial_cls = mock_client_classes
    assert serial_cls.call_count == 1


async def test_flow_cannot_open_connection(
    hass: HomeAssistant, mock_modbus_client: MagicMock
) -> None:
    mock_modbus_client.connect.side_effect = None
    mock_modbus_client.connect.return_value = False
    result = await _start(hass, "serial")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(SERIAL_ENTRY_DATA)
    )
    assert result["errors"] == {"base": "cannot_connect_serial"}


async def test_flow_empty_serial_number(
    hass: HomeAssistant, mock_modbus_client: MagicMock
) -> None:
    """A meter answering with an empty serial is not accepted."""
    with patch.object(config_flow, "_read_info", return_value={"serial_number": ""}):
        result = await _start(hass, "network")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _form_input(ENTRY_DATA)
        )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_flow_already_configured(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    result = await _start(hass, "serial")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(SERIAL_ENTRY_DATA)
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def _start_reconfigure(
    hass: HomeAssistant, entry: MockConfigEntry, step: str
) -> dict[str, Any]:
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


async def test_reconfigure_network(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    result = await _start_reconfigure(hass, config_entry, "reconfigure_network")
    assert result["step_id"] == "reconfigure_network"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input({**ENTRY_DATA, "host": "10.0.0.5"})
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data["host"] == "10.0.0.5"


async def test_reconfigure_switch_to_serial(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    result = await _start_reconfigure(hass, config_entry, "reconfigure_serial")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(SERIAL_ENTRY_DATA)
    )
    assert result["reason"] == "reconfigure_successful"
    assert dict(config_entry.data) == SERIAL_ENTRY_DATA


async def test_reconfigure_wrong_meter(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    mock_modbus_client.registers[0x4000] = 0x9999
    result = await _start_reconfigure(hass, config_entry, "reconfigure_network")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(ENTRY_DATA)
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_meter"


async def test_reconfigure_cannot_connect(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_modbus_client: MagicMock
) -> None:
    config_entry.add_to_hass(hass)
    mock_modbus_client.read_holding_registers.side_effect = ModbusException("x")
    result = await _start_reconfigure(hass, config_entry, "reconfigure_network")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], _form_input(ENTRY_DATA)
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_modbus_address_stored_as_int(
    hass: HomeAssistant, mock_modbus_client: MagicMock
) -> None:
    """The number selector sends 5.0; the entry keeps 5."""
    result = await _start(hass, "network")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**_form_input(ENTRY_DATA), "slave_id": 5.0}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["slave_id"] == 5
    assert isinstance(result["data"]["slave_id"], int)
