"""Tests for Batch 1 optimizations: live Vehicle Profile sync, tune-mismatch warning, and Spark TSV."""

from __future__ import annotations

from unittest.mock import patch

from fastapi.testclient import TestClient

from holley_can.bootstrap import build_dashboard_runtime
from holley_can.tuning.ve_optimizer import VETableOptimizer


def test_vehicle_profile_api_updates_all_services_and_persists_yaml(tmp_path):
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text("api:\n  port: 8420\n", encoding="utf-8")

    runtime = build_dashboard_runtime(
        interface="simulator",
        channel="multi_cycle",
        config_dict={"storage": {"database": str(tmp_path / "test.db")}},
    )
    client = TestClient(runtime.app)

    g_res = client.get("/api/profile")
    assert g_res.status_code == 200
    assert g_res.json()["status"] == "success"

    with patch("holley_can.routes.profile._resolve_config_yaml_path", return_value=cfg_file):
        p_res = client.post(
            "/api/profile",
            json={
                "vehicle": "1969 Camaro Twin Turbo LS",
                "engine": "6.0L LQ4 Forged",
                "camshaft": "BTR Stage 2 Turbo",
                "turbo": "Twin 66mm @ 18 PSI",
                "ignition": "Holley LS 58x",
                "fuel_system": "43.5 PSI Base 1:1 Boost-Ref",
                "transmission": "4L80E",
                "rear_axle": "3.42:1",
                "final_drive_ratio": 3.42,
                "tire_diameter_in": 28.0,
                "limits": {
                    "base_fuel_psi": 43.5,
                    "standard_boost_min_psi": 10.0,
                    "standard_boost_max_psi": 18.0,
                    "pump_blend_boost_cut_psi": 21.0,
                    "max_e85_boost_psi": 26.0,
                    "max_rpm": 7200.0,
                    "min_coolant_f": 165.0,
                },
                "save_to_config": True,
            },
        )
    assert p_res.status_code == 200
    body = p_res.json()
    assert body["status"] == "success"
    assert body["profile"]["vehicle"] == "1969 Camaro Twin Turbo LS"
    assert body["matrix"]["base_fuel_psi"] == 43.5
    assert body["saved_config_path"] == str(cfg_file)

    # Verify AlertEngine overboost threshold synced live (101.325 + 21 * 6.89476 ≈ 246.1 kPa)
    assert runtime.alert_engine.config.overboost_map_kpa > 240.0

    # Verify Gemini status reports new vehicle live
    st = client.get("/api/copilot/status").json()
    assert st["vehicle"] == "1969 Camaro Twin Turbo LS"

    # Verify config.yaml preserved existing keys and wrote vehicle block
    written = cfg_file.read_text(encoding="utf-8")
    assert "port: 8420" in written
    assert "1969 Camaro Twin Turbo LS" in written


def test_startup_apply_syncs_profile_and_emits_spark_tsv(tmp_path):
    runtime = build_dashboard_runtime(
        interface="simulator",
        channel="multi_cycle",
        config_dict={"storage": {"database": str(tmp_path / "test.db")}},
    )
    client = TestClient(runtime.app)

    res = client.post(
        "/api/startup/apply_studio",
        json={
            "build_name": "347 Windsor Foxbody",
            "engine_family": "sbf_windsor",
            "displacement_cid": 347,
            "aspiration": "na",
            "base_fuel_psi": 43.5,
            "redline_rpm": 6600,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["matrix"]["platform"] == "347 Windsor Foxbody"
    assert body["matrix"]["base_fuel_psi"] == 43.5
    assert body["matrix"]["holley_tsv_spark"] is not None
    assert len(body["matrix"]["holley_tsv_spark"].splitlines()) == 16

    st = client.get("/api/copilot/status").json()
    assert st["vehicle"] == "347 Windsor Foxbody"


def test_tune_mismatch_warning_detects_stale_datalog_vs_loaded_terx():
    opt = VETableOptimizer()
    opt.loaded_terx_path = "C:/Holley/my_tune_v4.terx"
    opt.last_source = "pass_01.dlz"

    # Mismatching embedded tune -> warning emitted
    opt.last_datalog_embedded_tune = "my_tune_v1.terx"
    opt._invalidate_cache()
    p1 = opt.get_matrix_payload()
    assert p1["tune_mismatch_warning"] is not None
    assert "my_tune_v1.terx" in p1["tune_mismatch_warning"]
    assert "my_tune_v4.terx" in p1["tune_mismatch_warning"]

    # Matching embedded tune (case-insensitive) -> no warning
    opt.last_datalog_embedded_tune = "MY_TUNE_V4.TERX"
    opt._invalidate_cache()
    p2 = opt.get_matrix_payload()
    assert p2["tune_mismatch_warning"] is None
