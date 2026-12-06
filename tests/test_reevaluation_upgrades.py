"""
Tests for Phase 1-4 reevaluation upgrades:
  - Multi-turn GeminiAgent history, model switching, and new grounded tools
  - Lambda-scale VE optimization and DFCO handling
  - Unified fuel-pressure audit threshold consistency
  - GET /api/alerts active alert reporting
  - Upload filename sanitization & download/load path traversal protection
  - Dynamic vehicle profile normalization & config propagation
  - .terx dynamic chunk_start and boosted E85 spark table decoding
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from holley_can.agent_api import DashboardBroadcaster, create_app
from holley_can.alerts import Alert, AlertEngine, Severity
from holley_can.gemini_agent import GeminiAgent, build_system_instruction
from holley_can.terx_parser import (
    CHUNK_A7_MAP_AXIS_OFFSET,
    CHUNK_A7_RPM_AXIS_OFFSET,
    CHUNK_A7_VE_TABLE_OFFSET,
    CHUNK_FOOTER_ID,
    CHUNK_ID_FUEL_TABLES,
    CHUNK_ID_SPARK_CONFIG,
    TERX_MAGIC,
    TerxCalibration,
)
from holley_can.tune_optimizer import (
    PostPullDetector,
    VETableOptimizer,
    normalize_vehicle_spec,
)


def _make_stub_app(alert_engine=None, app_config=None):
    listener = MagicMock()
    listener._running = True
    listener.interface = "simulator"
    listener.channel = "virtual"
    listener.ecu_serial = "TEST123"
    listener.stats = {"frames": 0}
    listener.get_live_snapshot.return_value = {}
    listener.get_discovery_info.return_value = {}
    listener.subscribe = MagicMock()
    listener.start = AsyncMock()
    listener.stop = AsyncMock()

    storage = MagicMock()
    storage.initialize = AsyncMock()
    storage.query_alerts = AsyncMock(return_value=[])
    storage.query_history = AsyncMock(return_value=[])
    storage.get_db_stats = AsyncMock(return_value={})

    broadcaster = DashboardBroadcaster()
    return create_app(
        listener=listener,
        storage=storage,
        broadcaster=broadcaster,
        alert_engine=alert_engine,
        app_config=app_config,
    )


def _build_synthetic_terx(spark_base: float = 10.0, chunk_start: int = 0x1170) -> bytes:
    """Constructs a minimal valid .terx binary with Fuel (0x00A7) and Spark (0x00A1) chunks."""
    header = struct.pack("<6I", TERX_MAGIC, 4, 12, 239, 3, chunk_start)
    icf_dir = bytearray(chunk_start - 24 + 12)  # directory + 12-byte gap before chunk_start + 12
    comment = b"Test Boosted E85 Tune\x00"
    icf_dir[0 : len(comment)] = comment

    # Chunk 0x00A7 (Fuel tables)
    fuel_payload = bytearray(CHUNK_A7_RPM_AXIS_OFFSET - 12 + 64)
    map_vals = [20.0 + i * 16.0 for i in range(16)]
    rpm_vals = [500.0 + i * 450.0 for i in range(16)]
    ve_vals = [65.0 + (i % 16) * 1.5 for i in range(256)]
    fuel_payload[CHUNK_A7_MAP_AXIS_OFFSET - 12 : CHUNK_A7_MAP_AXIS_OFFSET - 12 + 64] = struct.pack("<16f", *map_vals)
    fuel_payload[CHUNK_A7_VE_TABLE_OFFSET - 12 : CHUNK_A7_VE_TABLE_OFFSET - 12 + 1024] = struct.pack("<256f", *ve_vals)
    fuel_payload[CHUNK_A7_RPM_AXIS_OFFSET - 12 : CHUNK_A7_RPM_AXIS_OFFSET - 12 + 64] = struct.pack("<16f", *rpm_vals)
    fuel_chunk = struct.pack("<III", CHUNK_ID_FUEL_TABLES, 1, len(fuel_payload) + 12) + bytes(fuel_payload)

    # Chunk 0x00A1 (Spark table with low boosted E85 timing avg ~ 9-11 deg)
    spark_vals = [spark_base + (i % 16) * 0.4 - (i // 16) * 0.3 for i in range(256)]
    spark_payload = b"\x00" * 16 + struct.pack("<256f", *spark_vals)
    spark_chunk = struct.pack("<III", CHUNK_ID_SPARK_CONFIG, 1, len(spark_payload) + 12) + spark_payload

    buf = bytearray(header + icf_dir + fuel_chunk + spark_chunk)
    buf.extend(struct.pack("<III", CHUNK_FOOTER_ID, 1, 16))
    crc = zlib.crc32(buf) & 0xFFFFFFFF
    buf.extend(struct.pack(">I", crc))
    return bytes(buf)


def test_lambda_mode_ve_optimization_and_dfco():
    opt = VETableOptimizer(base_fuel_psi=58.0, min_hits=5)
    t = 100.0
    # Feed 10 steady-state Lambda samples: actual 0.88 vs target 0.80 (+10% lean)
    for _ in range(10):
        ok = opt.ingest_row({
            "timestamp_s": t,
            "rpm": 5000.0,
            "map_kpa": 175.0,
            "tps": 95.0,
            "afr_avg": 0.88,
            "target_afr": 0.80,
            "coolant_temp": 185.0,
            "closed_loop_comp": 0.0,
            "current_learn": 0.0,
            "fuel_pressure": 69.0,  # ~58 + 10.7 psi boost
            "baro_kpa": 101.325,
            "fuel_pw": 10.0,
        })
        assert ok is True
        t += 0.05

    # Feed a Lambda DFCO sample (high RPM, closed throttle, Lambda > 1.15)
    dfco_ok = opt.ingest_row({
        "timestamp_s": t + 0.05,
        "rpm": 3200.0,
        "map_kpa": 30.0,
        "tps": 0.5,
        "afr_avg": 1.30,
        "target_afr": 1.00,
        "coolant_temp": 185.0,
        "fuel_pw": 2.0,
    })
    assert dfco_ok is False
    assert opt.dfco_rejected_samples == 1

    payload = opt.get_matrix_payload()
    assert payload["fuel_unit"] == "lambda"
    row_175 = next(r for r in payload["rows"] if r["map_kpa"] == 175)
    cell_5000 = next(c for c in row_175["cells"] if c["rpm"] == 5000)
    assert cell_5000["hits"] == 10
    assert cell_5000["raw_correction_pct"] == pytest.approx(10.0, abs=0.5)
    assert cell_5000["correction_pct"] == 5.0  # capped at max_step_pct


def test_terx_dynamic_chunk_start_and_low_timing_spark():
    raw = _build_synthetic_terx(spark_base=9.5, chunk_start=0x1200)
    cal = TerxCalibration.from_bytes(raw)
    assert cal.checksum_verified is True
    assert cal.chunk_start_offset == 0x120C
    assert len(cal.ve_table) == 16
    assert cal.base_spark_table is not None
    # Round-trip serialization preserves dynamic chunk_start_offset and valid CRC
    rebuilt = TerxCalibration.from_bytes(cal.to_bytes())
    assert rebuilt.checksum_verified is True
    assert rebuilt.chunk_start_offset == 0x120C


def test_gemini_multi_turn_history_and_new_tools():
    opt = VETableOptimizer(base_fuel_psi=58.0)
    det = PostPullDetector(base_fuel_psi=58.0)
    # Seed a synthetic WOT pull scorecard
    samples = [
        {
            "timestamp_s": 1.0 + i * 0.1,
            "rpm": 4000.0 + i * 200.0,
            "map_kpa": 200.0,
            "tps": 98.0,
            "afr_avg": 11.4,
            "target_afr": 11.5,
            "fuel_pressure": 72.3,
            "baro_kpa": 101.325,
            "vehicle_speed": 60.0 + i * 5.0,
            "trans_gear": 3,
        }
        for i in range(6)
    ]
    card = det.build_scorecard(samples, duration_s=0.6)
    det.recent_scorecards.insert(0, card)

    # Load synthetic .terx into optimizer
    opt.load_terx_tune(_build_synthetic_terx())

    agent = GeminiAgent(ve_optimizer=opt, pull_detector=det, api_key=None, max_history_turns=2)
    assert agent.set_model("gemini-2.5-pro") == "gemini-2.5-pro"

    sc = agent.get_recent_pull_scorecards()
    assert sc["count"] == 1
    assert sc["latest"]["peak_rpm"] == 5000.0

    cal_info = agent.inspect_loaded_calibration()
    assert cal_info["loaded"] is True
    assert cal_info["spark_table_summary"] is not None

    # Test bounded history across 3 turns (max_history_turns=2 -> 4 messages)
    import asyncio
    for q in ("How is my idle?", "Check boost safety", "Check VE trims"):
        res = asyncio.run(agent.ask(q))
        assert "answer" in res
    assert agent.history_length == 4
    cleared = agent.clear_history()
    assert cleared == 4
    assert agent.history_length == 0


def test_normalize_vehicle_spec_and_dynamic_prompt():
    custom = normalize_vehicle_spec({
        "name": "1993 Fox Mustang 5.3L Turbo",
        "engine": "5.3L LM7",
        "rear_axle_ratio": 3.55,
        "tire_diameter_in": 27.5,
        "target_base_fuel_pressure_psi": 43.5,
        "pump_blend_boost_cut_psi": 14.0,
        "max_rpm": 6500,
    })
    assert custom["vehicle"] == "1993 Fox Mustang 5.3L Turbo"
    assert custom["final_drive_ratio"] == 3.55
    assert custom["limits"]["base_fuel_psi"] == 43.5
    assert custom["limits"]["pump_blend_boost_cut_psi"] == 14.0
    prompt = build_system_instruction(custom)
    assert "1993 Fox Mustang 5.3L Turbo" in prompt
    assert "43.5 PSI" in prompt


def test_api_alerts_and_security_hardening():
    ae = AlertEngine()
    ae._active["lean_afr"] = Alert(
        alert_type="lean_afr",
        severity=Severity.CRITICAL,
        channel="afr_avg",
        message="Lean condition detected",
        value=13.2,
        threshold=12.0,
    )
    app = _make_stub_app(
        alert_engine=ae,
        app_config={
            "vehicle": {"name": "Custom LS Swap", "target_base_fuel_pressure_psi": 55.0},
            "ai": {"model": "gemini-2.5-pro"},
        },
    )
    client = TestClient(app)

    # 1. GET /api/alerts returns active alerts
    r = client.get("/api/alerts?active_only=true")
    assert r.status_code == 200
    body = r.json()
    assert len(body["active"]) == 1
    assert body["active"][0]["alert_type"] == "lean_afr"

    # 2. Config propagated to copilot status + model/reset endpoints
    st = client.get("/api/copilot/status").json()
    assert st["model"] == "gemini-2.5-pro"
    assert st["vehicle"] == "Custom LS Swap"
    assert client.post("/api/copilot/set_model", json={"model": "gemini-2.5-flash"}).json()["model"] == "gemini-2.5-flash"
    assert client.post("/api/copilot/reset_chat").json()["status"] == "success"

    # 3. Upload rejects disallowed extensions
    bad_up = client.post("/api/terx/upload", files={"file": ("malware.exe", b"MZ...", "application/octet-stream")})
    assert bad_up.status_code == 400

    # 4. Download rejects path traversal outside allowed directories
    bad_dl = client.get("/api/terx/download", params={"path": "C:/Windows/System32/drivers/etc/hosts"})
    assert bad_dl.status_code in (400, 403)
    bad_dl2 = client.get("/api/terx/download", params={"path": "C:/Windows/nonexistent.terx"})
    assert bad_dl2.status_code == 403


EXPECTED_ROUTES = {
    "/", "/ws", "/api/live", "/api/live/{channel}", "/api/history", "/api/alerts", "/api/discovery",
    "/api/health", "/api/history/channels", "/api/channels/catalog",
    "/api/hardware/status", "/api/hardware/diagnostics_log", "/api/hardware/adapters", "/api/hardware/reconnect",
    "/api/datalogs/discover", "/api/datalogs/analyze", "/api/datalog/upload",
    "/api/optimizer/matrix", "/api/optimizer/ingest_datalog", "/api/optimizer/reset",
    "/api/optimizer/history", "/api/optimizer/revert",
    "/api/terx/discover", "/api/terx/load", "/api/terx/upload", "/api/terx/export", "/api/terx/download",
    "/api/log/start", "/api/log/stop", "/api/log/status", "/api/log/sessions", "/api/log/export/{session_id}",
    "/api/copilot/ask", "/api/copilot/set_key", "/api/copilot/set_model", "/api/copilot/reset_chat",
    "/api/copilot/status", "/api/copilot/suggestions",
}


def test_all_routes_registered_after_router_split():
    app = _make_stub_app()
    registered = {getattr(r, "path", None) for r in app.routes}
    missing = EXPECTED_ROUTES - registered
    assert not missing, f"Routes lost in router split: {sorted(missing)}"


def test_lazy_import_routes_do_not_raise():
    """Route modules use function-level relative imports that static analysis cannot verify."""
    client = TestClient(_make_stub_app())
    for path in ("/api/datalogs/discover", "/api/terx/discover", "/api/optimizer/history", "/api/copilot/suggestions"):
        r = client.get(path)
        assert r.status_code == 200, f"{path} -> {r.status_code}: {r.text[:200]}"


def test_ingest_datalog_rejects_path_outside_allowed_roots():
    client = TestClient(_make_stub_app())
    r = client.post("/api/optimizer/ingest_datalog", json={"path": "C:/Windows/System32/evil.dl"})
    assert r.status_code == 403
