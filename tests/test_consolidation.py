"""Tests for Phase 1 backend consolidation: adapter factory, bootstrap, and OpenAPI schemas."""

from __future__ import annotations

from app.hardware.factory import create_hardware_adapter, default_channel_for_interface
from app.hardware.holley_usbcan import HolleyUsbCanAdapter
from app.hardware.simulator import VirtualSimulatorAdapter
from app.hardware.socketcan import SocketCanAdapter
from app.hardware.usb_can import UsbCanAdapter
from holley_can.bootstrap import build_dashboard_runtime


def test_default_channel_for_interface():
    assert default_channel_for_interface("holley") == "HOLLEY_USBCAN_0"
    assert default_channel_for_interface("holley_usbcan") == "HOLLEY_USBCAN_0"
    assert default_channel_for_interface("simulator") == "multi_cycle"
    assert default_channel_for_interface("pcan") == "PCAN_USBBUS1"
    assert default_channel_for_interface("socketcan") == "can0"


def test_create_hardware_adapter_types():
    assert isinstance(create_hardware_adapter("holley"), HolleyUsbCanAdapter)
    assert isinstance(create_hardware_adapter("simulator", scenario_name="multi_cycle"), VirtualSimulatorAdapter)
    assert isinstance(create_hardware_adapter("socketcan", channel="can0"), SocketCanAdapter)
    assert isinstance(create_hardware_adapter("pcan", channel="PCAN_USBBUS1"), UsbCanAdapter)


def test_build_dashboard_runtime_and_openapi_schemas(tmp_path):
    db_path = str(tmp_path / "test_bootstrap.db")
    runtime = build_dashboard_runtime(
        interface="simulator",
        channel="sim_virtual0",
        config_dict={"storage": {"database": db_path}},
    )
    assert runtime.listener.interface == "simulator"
    assert runtime.listener.channel == "multi_cycle"

    schema = runtime.app.openapi()
    components = schema["components"]["schemas"]
    for expected in (
        "LiveTelemetryResponse",
        "ChannelsCatalogResponse",
        "HealthResponse",
        "HardwareStatusResponse",
        "HardwareReconnectRequest",
        "CopilotAskRequest",
        "CopilotStatusResponse",
    ):
        assert expected in components, f"Missing OpenAPI schema: {expected}"


def test_clean_slate_defaults(tmp_path):
    from unittest.mock import MagicMock
    from holley_can.tuning.watcher import AutoHandoffWatcher

    db_path = str(tmp_path / "test_clean.db")
    runtime = build_dashboard_runtime(config_dict={"storage": {"database": db_path}})
    assert runtime.listener.interface != "simulator"

    watcher = AutoHandoffWatcher(MagicMock(), MagicMock(), MagicMock())
    assert watcher.preload_latest is False
