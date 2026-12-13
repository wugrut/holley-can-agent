"""Tests for the Holley Terminator X Startup Base Tune Generator & API routes."""

from __future__ import annotations

import struct
import zlib

from fastapi.testclient import TestClient

from holley_can.bootstrap import build_dashboard_runtime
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
from holley_can.tuning.startup_builder import (
    STARTER_PRESETS,
    generate_startup_tune,
    render_startup_guide_html,
    resample_2d_table,
)


def _build_synthetic_terx_with_spark() -> bytes:
    """Build a valid synthetic .terx containing both Fuel (0x00A7) and Spark (0x00A1) chunks."""
    map_axis = [float(25 + i * 15) for i in range(16)]
    rpm_axis = [float(500 + i * 450) for i in range(16)]
    ve_matrix = [[40.0 + r * 2.5 + c * 1.2 for c in range(16)] for r in range(16)]
    spark_matrix = [[max(8.0, 34.0 - r * 1.2 + c * 0.2) for c in range(16)] for r in range(16)]

    header = struct.pack("<IIIIII", TERX_MAGIC, 4, 12, 239, 3, 0x1170)
    comment = b"Test Base Wizard Cal\x00Wizard 3.0\x00"
    icf_dir = comment + b"\x00" * (0x1170 - 24 - len(comment))
    gap = b"\x00" * 12

    # Fuel Tables chunk 0x00A7
    fuel_payload = bytearray(b"\x00" * 3000)
    struct.pack_into("<16f", fuel_payload, CHUNK_A7_MAP_AXIS_OFFSET - 12, *map_axis)
    struct.pack_into("<256f", fuel_payload, CHUNK_A7_VE_TABLE_OFFSET - 12, *[v for row in ve_matrix for v in row])
    struct.pack_into("<16f", fuel_payload, CHUNK_A7_RPM_AXIS_OFFSET - 12, *rpm_axis)
    chunk_a7 = struct.pack("<III", CHUNK_ID_FUEL_TABLES, 3, len(fuel_payload) + 12) + bytes(fuel_payload)

    # Spark Config chunk 0x00A1
    spark_payload = bytearray(b"\x00" * 1600)
    struct.pack_into("<256f", spark_payload, 128, *[v for row in spark_matrix for v in row])
    chunk_a1 = struct.pack("<III", CHUNK_ID_SPARK_CONFIG, 3, len(spark_payload) + 12) + bytes(spark_payload)

    footer_header = struct.pack("<III", CHUNK_FOOTER_ID, 1, 16)
    raw_before_crc = header + icf_dir + gap + chunk_a1 + chunk_a7 + footer_header
    crc = zlib.crc32(raw_before_crc) & 0xFFFFFFFF
    return raw_before_crc + struct.pack(">I", crc)


def test_generate_na_vs_boosted_axes_and_timing():
    na = generate_startup_tune({
        "build_name": "NA 6.0 LS",
        "aspiration": "na",
        "displacement_cid": 364,
        "redline_rpm": 6600,
        "cam_profile": "mild_street",
        "fuel_type": "pump_93",
        "map_sensor_bar": 1.0,
        "injector_lb_hr": 42,
    })
    boosted = generate_startup_tune({
        "build_name": "Turbo 5.3 LS",
        "aspiration": "turbo",
        "target_boost_psi": 16.0,
        "displacement_cid": 325,
        "redline_rpm": 6800,
        "cam_profile": "stage2_choppy",
        "fuel_type": "pump_93",
        "map_sensor_bar": 3.0,
        "injector_lb_hr": 80,
    })

    # Axes are 16 points strictly increasing
    for res in (na, boosted):
        assert len(res["rpm_axis"]) == 16
        assert len(res["map_axis_asc"]) == 16
        assert res["rpm_axis"] == sorted(res["rpm_axis"])
        assert len(set(res["rpm_axis"])) == 16
        assert res["map_axis_asc"] == sorted(res["map_axis_asc"])
        assert len(set(res["map_axis_asc"])) == 16
        assert len(res["ve_table_asc"]) == 16
        assert len(res["spark_table_asc"]) == 16
        assert len(res["afr_table_asc"]) == 16

    # NA tops out at atmospheric 105 kPa; boosted extends past 200 kPa
    assert na["map_axis_asc"][-1] == 105
    assert boosted["map_axis_asc"][-1] >= 220

    # Peak boost timing must be significantly retarded compared to NA WOT timing
    assert boosted["summary"]["peak_boost_spark_deg"] < na["summary"]["na_wot_spark_deg"] - 8.0

    # Stage 2 choppy cam sets higher hot idle RPM & idle spark than mild street
    assert boosted["summary"]["hot_idle_rpm"] > na["summary"]["hot_idle_rpm"]
    assert boosted["summary"]["idle_spark_deg"] > na["summary"]["idle_spark_deg"]


def test_preflight_warnings_detect_undersized_injectors_map_and_low_octane():
    res = generate_startup_tune({
        "build_name": "Risky Turbo Build",
        "aspiration": "turbo",
        "target_boost_psi": 20.0,
        "displacement_cid": 370,
        "compression_ratio": 10.5,
        "fuel_type": "pump_87",
        "map_sensor_bar": 2.0,
        "injector_lb_hr": 36.0,
        "base_fuel_psi": 43.5,
        "boost_referenced_fpr": False,
    })
    crit_titles = [w["title"] for w in res["warnings"] if w["level"] == "critical"]
    warn_titles = [w["title"] for w in res["warnings"] if w["level"] == "warning"]

    assert any("Injectors Undersized" in t for t in crit_titles)
    assert any("MAP Sensor Too Small" in t for t in crit_titles)
    assert any("87 Octane" in t for t in crit_titles)
    assert any("Non-Boost-Referenced" in t for t in warn_titles)


def test_e85_requires_more_fuel_flow_and_cold_crank():
    gas = generate_startup_tune({"fuel_type": "pump_93", "injector_lb_hr": 80, "aspiration": "turbo", "target_boost_psi": 14, "map_sensor_bar": 3})
    e85 = generate_startup_tune({"fuel_type": "e85", "injector_lb_hr": 80, "aspiration": "turbo", "target_boost_psi": 14, "map_sensor_bar": 3})

    assert e85["summary"]["est_peak_idc_pct"] > gas["summary"]["est_peak_idc_pct"] * 1.25
    assert e85["warmup_schedule"][0]["cranking_fuel_pct"] > gas["warmup_schedule"][0]["cranking_fuel_pct"]


def test_resample_2d_table_preserves_linear_plane():
    src_m = [0.0, 100.0]
    src_r = [0.0, 1000.0]
    src_t = [[10.0, 30.0], [50.0, 70.0]]
    dst = resample_2d_table(src_m, src_r, src_t, [50.0], [500.0])
    assert dst == [[40.0]]


def test_render_startup_guide_html_contains_build_and_tables():
    res = generate_startup_tune(STARTER_PRESETS[1]["spec"])
    doc = render_startup_guide_html(res)
    assert "Holley Terminator X — Startup Calibration Sheet" in doc
    assert res["spec"]["build_name"] in doc
    assert "16×16 Base Fuel VE Table" in doc
    assert "16×16 Base Spark Timing Table" in doc


def test_startup_api_routes_apply_studio_and_patch_terx(tmp_path):
    base_terx = tmp_path / "wizard_base.terx"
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

    # 1. Presets endpoint
    p_res = client.get("/api/startup/presets")
    assert p_res.status_code == 200
    presets = p_res.json()["presets"]
    assert len(presets) >= 4

    # 2. Generate endpoint
    spec = dict(presets[1]["spec"])
    g_res = client.post("/api/startup/generate", json=spec)
    assert g_res.status_code == 200
    g_body = g_res.json()
    assert g_body["status"] == "success"
    assert len(g_body["tsv"]["ve"].splitlines()) == 16

    # 3. Load directly into Tuning Studio
    a_res = client.post("/api/startup/apply_studio", json=spec)
    assert a_res.status_code == 200
    a_body = a_res.json()
    assert a_body["status"] == "success"
    assert a_body["matrix"]["rpm_axis"] == g_body["rpm_axis"]
    assert a_body["matrix"]["rows"][0]["cells"][0]["spark_deg"] is not None

    # 4. Patch into base .terx with verified CRC-32 and Spark table update
    patch_res = client.post(
        "/api/startup/patch_terx",
        json={**spec, "source_path": str(base_terx), "patch_spark": True, "update_fuel_axes": False},
    )
    assert patch_res.status_code == 200
    patch_body = patch_res.json()
    assert patch_body["status"] == "success"
    assert patch_body["checksum_verified"] is True
    assert patch_body["spark_patched"] is True

    patched_path = tmp_path / patch_body["output_filename"]
    assert patched_path.exists()
    reloaded = TerxCalibration.from_file(patched_path)
    assert reloaded.checksum_verified is True
    assert reloaded.base_spark_table is not None

    # 5. Printable HTML guide download
    html_res = client.post("/api/startup/export_guide", json=spec)
    assert html_res.status_code == 200
    assert "text/html" in html_res.headers["content-type"]
    assert spec["build_name"] in html_res.text
