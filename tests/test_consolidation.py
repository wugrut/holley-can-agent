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


def test_boost_safety_extrapolation_add_only():
    from holley_can.tuning.ve_optimizer import VETableOptimizer

    opt = VETableOptimizer()
    # Use deterministic turbo axes independent of any local .terx files on disk
    opt.map_axis = [20, 35, 50, 65, 80, 95, 105, 120, 140, 160, 180, 200, 220, 240, 250, 260]
    opt.rpm_axis = [500, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000, 5500, 6000, 6250, 6500, 6750, 7000]
    opt.reset()
    # Feed enough steady-state lean samples at 180 kPa / 4500 RPM (needs +fuel)
    # and rich samples at 180 kPa / 5500 RPM (needs -fuel)
    for i in range(15):
        opt.ingest_row({
            "timestamp_s": i * 0.1,
            "rpm": 4500.0,
            "map_kpa": 180.0,
            "tps": 90.0,
            "coolant_temp": 190.0,
            "afr_avg": 12.1,
            "target_afr": 11.5,
            "cl_comp": 4.0,
            "learn_status": 0.0,
            "fuel_pressure": 70.0,
        })
    for i in range(15):
        opt.ingest_row({
            "timestamp_s": 2.0 + i * 0.1,
            "rpm": 5500.0,
            "map_kpa": 180.0,
            "tps": 90.0,
            "coolant_temp": 190.0,
            "afr_avg": 10.8,
            "target_afr": 11.5,
            "cl_comp": -4.0,
            "learn_status": 0.0,
            "fuel_pressure": 70.0,
        })

    def find_cell(payload, map_kpa, rpm):
        for row in payload["rows"]:
            if row["map_kpa"] == map_kpa:
                for c in row["cells"]:
                    if c["rpm"] == rpm:
                        return c
        raise AssertionError(f"Cell {map_kpa} kPa @ {rpm} RPM not found")

    # Default (off): higher unvisited boost row (220 kPa) stays untouched
    off = opt.get_matrix_payload(boost_safety_extrapolate=False)
    assert off["projected_cells"] == 0
    assert find_cell(off, 220, 4500)["projected"] is False
    assert find_cell(off, 220, 4500)["correction_pct"] == 0.0

    # Enabled (on): lean column projects +fuel upward to 220 kPa, rich column does NOT project -fuel
    on = opt.get_matrix_payload(boost_safety_extrapolate=True)
    assert on["projected_cells"] > 0
    lean_upper = find_cell(on, 220, 4500)
    assert lean_upper["projected"] is True
    assert lean_upper["confidence"] == "projected"
    assert lean_upper["correction_pct"] > 0.0
    assert lean_upper["recommended_ve"] > lean_upper["base_ve"]

    rich_upper = find_cell(on, 220, 5500)
    assert rich_upper["projected"] is False
    assert rich_upper["correction_pct"] == 0.0

    # Vacuum rows (<= 105 kPa) are never projected
    vac = find_cell(on, 65, 4500)
    assert vac["projected"] is False


def test_numpy_byte_swap_4_and_bilinear_ve_and_bank_alert():
    from holley_can.dl_parser import _byte_swap_4
    from holley_can.tuning.post_pull import PostPullDetector
    from holley_can.tuning.ve_optimizer import VETableOptimizer

    # 1. NumPy byte swap handles exact multiples of 4 and trailing bytes
    assert _byte_swap_4(b"\x01\x02\x03\x04\x05\x06\x07\x08") == b"\x04\x03\x02\x01\x08\x07\x06\x05"
    assert _byte_swap_4(b"\x01\x02\x03\x04\xaa\xbb") == b"\x04\x03\x02\x01\xaa\xbb"

    # 2. Bilinear 4-cell attribution & IAT heat-soak filtering
    opt = VETableOptimizer(min_hits=1)
    opt.map_axis = [20, 35, 50, 65, 80, 95, 105, 120, 140, 160, 180, 200, 220, 240, 250, 260]
    opt.rpm_axis = [500, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000, 5500, 6000, 6250, 6500, 6750, 7000]
    opt.reset()

    # Midpoint between 160/180 kPa and 4000/4500 RPM -> 0.25 weight to each of the 4 straddling cells
    accepted = opt.ingest_row({
        "timestamp_s": 0.1,
        "rpm": 4250.0,
        "map_kpa": 170.0,
        "tps": 80.0,
        "coolant_temp": 190.0,
        "iat": 110.0,
        "afr_avg": 12.0,
        "target_afr": 11.5,
        "cl_comp": 3.0,
        "fuel_pressure": 68.0,
    })
    assert accepted is True
    payload = opt.get_matrix_payload()
    assert payload["cells_populated"] == 4

    # High-IAT heat soak (> 165 F) is rejected from VE learning
    rejected = opt.ingest_row({
        "timestamp_s": 0.2,
        "rpm": 4250.0,
        "map_kpa": 170.0,
        "tps": 80.0,
        "coolant_temp": 190.0,
        "iat": 175.0,
        "afr_avg": 12.0,
        "target_afr": 11.5,
        "fuel_pressure": 68.0,
    })
    assert rejected is False

    # 3. Bank-to-bank wideband imbalance alert under boost
    detector = PostPullDetector()
    card = detector.build_scorecard([
        {
            "timestamp_s": i * 0.1,
            "rpm": 5200.0,
            "map_kpa": 190.0,
            "baro_kpa": 101.3,
            "tps": 95.0,
            "afr_left": 11.1,
            "afr_right": 12.1,
            "afr_avg": 11.6,
            "target_afr": 11.5,
            "fuel_pressure": 71.0,
        }
        for i in range(6)
    ])
    assert card["max_bank_afr_delta"] == 1.0
    assert any(a["code"] == "bank_imbalance" for a in card["safety_alerts"])


def test_key_store_autosave_knock_advisor_and_preset_channels(tmp_path):
    import re
    from pathlib import Path
    from holley_can.key_store import load_api_key, save_api_key
    from holley_can.protocol import CHANNEL_BY_NAME
    from holley_can.tuning.ve_optimizer import VETableOptimizer

    # 1. Server-side DPAPI/file key store roundtrip
    key_file = tmp_path / ".gemini_key.bin"
    assert save_api_key("AIzaTestSecretKey123", path=key_file) is True
    assert load_api_key(path=key_file) == "AIzaTestSecretKey123"

    # 2. VE autosave roundtrip + knock timing pull advisor
    opt = VETableOptimizer(min_hits=1)
    opt.ingest_row({
        "timestamp_s": 0.1,
        "rpm": 5000.0,
        "map_kpa": 200.0,
        "tps": 90.0,
        "coolant_temp": 190.0,
        "afr_avg": 11.8,
        "target_afr": 11.5,
        "cl_comp": 2.0,
        "fuel_pressure": 72.0,
        "knock_retard": 2.5,
    })
    payload = opt.get_matrix_payload()
    knock_cells = [
        c for row in payload["rows"] for c in row["cells"] if c.get("suggested_spark_pull_deg", 0) > 0
    ]
    assert len(knock_cells) >= 1
    assert knock_cells[0]["suggested_spark_pull_deg"] == 3.0

    state_file = tmp_path / "ve_autosave.json"
    assert opt.save_state(state_file) is True
    opt2 = VETableOptimizer(min_hits=1)
    assert opt2.load_state(state_file) is True
    assert opt2.total_samples_ingested == opt.total_samples_ingested

    # 3. Every Live Dash preset channel in frontend/src/data/presets.ts exists in CHANNEL_BY_NAME
    presets_ts = Path(__file__).resolve().parent.parent / "frontend" / "src" / "data" / "presets.ts"
    preset_channels = re.findall(r'channel:\s*"([a-z0-9_]+)"', presets_ts.read_text(encoding="utf-8"))
    assert len(preset_channels) >= 20
    missing = [ch for ch in preset_channels if ch not in CHANNEL_BY_NAME]
    assert missing == [], f"Preset channels missing from CHANNEL_BY_NAME: {missing}"
