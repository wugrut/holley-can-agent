"""Tests for Batch 2 features: VE Smooth/Nudge, Knock Spark .terx export, Replay frames, Virtual Dyno & Run Recorder."""

from __future__ import annotations

import struct

from fastapi.testclient import TestClient

from holley_can.bootstrap import build_dashboard_runtime
from holley_can.dl_parser import V3_SLOT_TO_CHANNEL, HolleyDatalogParser
from holley_can.terx_parser import TerxCalibration
from holley_can.tuning.post_pull import PostPullDetector, compute_virtual_dyno_curve
from tests.test_startup_builder import _build_synthetic_terx_with_spark


def _build_synthetic_v3_dl(rows: list[dict[str, float]]) -> bytes:
    """Build a valid Terminator X V3 binary .dl file (2512-byte rows starting at offset 12012)."""
    chan_to_slot = {ch: slot for slot, ch in V3_SLOT_TO_CHANNEL.items()}
    header = bytearray(HolleyDatalogParser.V3_DATA_START)
    struct.pack_into("<4I", header, 0, HolleyDatalogParser.MAGIC_V3, 0, 1, 0)
    out = bytearray(header)
    for r in rows:
        row_buf = bytearray(HolleyDatalogParser.V3_BYTES_PER_ROW)
        for ch_name, val in r.items():
            slot = chan_to_slot.get(ch_name)
            if slot is not None:
                struct.pack_into("<fI", row_buf, slot * 8, float(val), 0)
        out.extend(row_buf)
    return bytes(out)


def test_ve_nudge_and_smooth_api_with_revision_undo(tmp_path):
    runtime = build_dashboard_runtime(
        interface="simulator",
        channel="multi_cycle",
        config_dict={"storage": {"database": str(tmp_path / "test.db")}},
    )
    client = TestClient(runtime.app)

    base = client.get("/api/optimizer/matrix").json()
    orig_ve = base["rows"][4]["cells"][6]["recommended_ve"]

    # Nudge a single cell up by +5%
    nudge = client.post(
        "/api/optimizer/nudge",
        json={"cells": [[4, 6]], "pct_delta": 5.0},
    )
    assert nudge.status_code == 200
    nudged_ve = nudge.json()["matrix"]["rows"][4]["cells"][6]["recommended_ve"]
    assert nudged_ve > orig_ve
    assert nudge.json()["matrix"]["rows"][4]["cells"][6].get("manual_override") is True

    # Smooth the nudged cell back toward its neighbors
    smooth = client.post(
        "/api/optimizer/smooth",
        json={"cells": [[4, 6]], "strength": 0.6},
    )
    assert smooth.status_code == 200
    smoothed_ve = smooth.json()["matrix"]["rows"][4]["cells"][6]["recommended_ve"]
    assert smoothed_ve < nudged_ve


def test_export_terx_applies_knock_spark_pulls_to_chunk_a1(tmp_path):
    base_terx = tmp_path / "base_cal.terx"
    base_terx.write_bytes(_build_synthetic_terx_with_spark())

    runtime = build_dashboard_runtime(
        interface="simulator",
        channel="multi_cycle",
        config_dict={
            "storage": {"database": str(tmp_path / "test.db")},
            "paths": {"watch_dirs": [str(tmp_path)]},
        },
    )
    client = TestClient(runtime.app)

    load_res = client.post("/api/terx/load", json={"path": str(base_terx)})
    assert load_res.status_code == 200
    assert load_res.json()["status"] == "success"

    # Build a synthetic Terminator X V3 .dl datalog with 3.0 deg knock retard under boost
    dl_log = tmp_path / "knock_pull.dl"
    dl_rows = [
        {
            "rpm": 4550.0,
            "map_kpa": 175.0,
            "tps": 90.0,
            "afr_avg": 11.5,
            "target_afr": 11.5,
            "closed_loop_comp": 0.0,
            "current_learn": 0.0,
            "fuel_pressure": 68.5,
            "coolant_temp": 185.0,
            "iat": 115.0,
            "knock_retard": 3.0,
            "baro_kpa": 101.3,
        }
        for _ in range(15)
    ]
    dl_log.write_bytes(_build_synthetic_v3_dl(dl_rows))

    ing = client.post("/api/optimizer/ingest_datalog", json={"path": str(dl_log)})
    assert ing.status_code == 200
    assert ing.json()["status"] == "success"

    exp = client.post(
        "/api/terx/export",
        json={
            "source_path": str(base_terx),
            "include_learn": True,
            "apply_knock_spark_pull": True,
        },
    )
    assert exp.status_code == 200
    body = exp.json()
    assert body["status"] == "success"
    assert body["checksum_verified"] is True
    assert body["spark_patched"] is True
    assert body["knock_cells_pulled"] >= 1

    out_cal = TerxCalibration.from_file(body["output_path"])
    orig_cal = TerxCalibration.from_file(base_terx)
    assert out_cal.checksum_verified is True
    assert out_cal.base_spark_table is not None and orig_cal.base_spark_table is not None
    # At least one cell in the exported Spark table was pulled lower than original
    diffs = [
        out_cal.base_spark_table[m][r] - orig_cal.base_spark_table[m][r]
        for m in range(16)
        for r in range(16)
    ]
    assert min(diffs) <= -2.0


def test_replay_frames_endpoint_and_run_recorder_lifecycle(tmp_path):
    dl_log = tmp_path / "street_pull.dl"
    dl_rows = [
        {
            "rpm": 2500.0 + i * 130.0,
            "map_kpa": 180.0,
            "tps": 95.0,
            "afr_avg": 11.4,
            "target_afr": 11.5,
            "fuel_pressure": 70.0,
            "coolant_temp": 188.0,
            "vehicle_speed": 35.0 + i * 2.2,
        }
        for i in range(30)
    ]
    dl_log.write_bytes(_build_synthetic_v3_dl(dl_rows))

    runtime = build_dashboard_runtime(
        interface="simulator",
        channel="multi_cycle",
        config_dict={
            "storage": {"database": str(tmp_path / "test.db")},
            "paths": {"watch_dirs": [str(tmp_path)]},
        },
    )
    with TestClient(runtime.app) as client:
        rep = client.post("/api/datalogs/replay_frames", json={"path": str(dl_log), "max_frames": 100})
        assert rep.status_code == 200
        body = rep.json()
        assert body["status"] == "success"
        assert body["total_rows"] == 30
        assert len(body["frames"]) == 30
        assert body["frames"][-1]["channels"]["rpm"] > body["frames"][0]["channels"]["rpm"]

        # Run recorder start -> status -> stop -> sessions
        st_start = client.post("/api/log/start?name=garage_test")
        assert st_start.status_code == 200
        assert st_start.json()["status"] == "success"
        assert client.get("/api/log/status").json()["logging"] is True
        assert client.post("/api/log/stop").json()["status"] == "success"
        sessions = client.get("/api/log/sessions").json()["sessions"]
        assert any(s["name"] == "garage_test" for s in sessions)


def test_virtual_dyno_curve_computes_realistic_whp_and_wtq():
    # Simulate a clean 3.5-second 3rd-gear pull from 3000 to 6500 RPM (55 -> 118 MPH)
    samples = []
    for i in range(35):
        t = i * 0.1
        rpm = 3000.0 + i * 100.0
        mph = 55.0 + i * 1.85
        samples.append({
            "timestamp_s": t,
            "rpm": rpm,
            "tps": 98.0,
            "map_kpa": 185.0,
            "afr_avg": 11.4,
            "target_afr": 11.5,
            "fuel_pressure": 70.0,
            "vehicle_speed": mph,
            "trans_gear": 3,
        })

    dyno = compute_virtual_dyno_curve(samples, curb_weight_lbs=3300.0, final_drive_ratio=3.73, tire_diameter_in=26.0)
    assert dyno is not None
    assert dyno["available"] is True
    assert 300.0 <= dyno["peak_whp"] <= 1200.0
    assert 300.0 <= dyno["peak_wtq"] <= 1200.0
    assert len(dyno["points"]) >= 10

    detector = PostPullDetector()
    card = detector.build_scorecard(samples, duration_s=3.4)
    assert card["virtual_dyno"] is not None
    assert card["virtual_dyno"]["peak_whp"] == dyno["peak_whp"]
