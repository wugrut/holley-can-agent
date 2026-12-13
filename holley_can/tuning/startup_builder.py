"""
startup_builder.py — Physics-based Holley Terminator X / X MAX Startup Base Tune Generator.

Generates conservative, safe-to-start 16x16 Fuel VE, Base Spark Timing, and Target AFR tables,
cold-start/idle schedules, injector duty-cycle engineering audits, and Terminator X V3 Wizard
setup checklists from user-provided engine, induction, fuel, ignition, and drivetrain specs.

IMPORTANT:
  - Generated Base VE tables include a conservative +6–8% safe-rich buffer under load.
  - Generated Base Spark tables include conservative first-fire timing margins and boost retard.
  - Always verify static timing with a timing light, fuel pressure, TPS autoset, and wideband O2
    reading during initial key-on / first-fire.
"""

from __future__ import annotations

import html
import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Tuple


@dataclass
class StartupBuildSpec:
    """Engine, induction, fuel, ignition, and drivetrain parameters for a new Terminator X build."""

    build_name: str = "New Terminator X Build"
    engine_family: str = "ls_gen3_4"
    cylinders: int = 8
    displacement_cid: float = 325.0
    compression_ratio: float = 9.5
    head_material: str = "aluminum"  # aluminum | iron
    cam_profile: str = "mild_street"  # stock | mild_street | stage2_choppy | aggressive_race
    redline_rpm: int = 6500
    aspiration: str = "na"  # na | turbo | supercharger_centri | supercharger_pd
    target_boost_psi: float = 0.0
    intercooler: str = "air_to_air"  # none | air_to_air | air_to_water
    map_sensor_bar: float = 1.0  # 1.0 | 2.0 | 3.0 | 4.0 | 5.0
    fuel_type: str = "pump_93"  # pump_87 | pump_91 | pump_93 | e85 | race_110
    injector_lb_hr: float = 42.0
    injector_rated_psi: float = 43.5
    base_fuel_psi: float = 58.0
    boost_referenced_fpr: bool = True
    ignition_trigger: str = "ls_24x"  # ls_24x | ls_58x | crank_hall | mag_distributor | tfi_hei
    transmission: str = "4l80e"  # manual | non_ecu_auto | 4l60e | 4l80e
    converter_stall_rpm: int = 2800
    rear_gear: float = 3.55
    tire_diameter_in: float = 27.0


ENGINE_FAMILY_META: Dict[str, Dict[str, Any]] = {
    "ls_gen3_4": {
        "label": "GM LS Gen III / IV (4.8 / 5.3 / 5.7 / 6.0 / 6.2)",
        "firing_order": "1-8-7-2-6-5-4-3",
        "base_na_wot_spark": 26.0,
        "ve_efficiency_bias": 1.03,
        "iac_type": "GM LS Stepper (4-wire) or DBW",
        "wizard_hint": "Terminator X Wizard → GM LS 24x or 58x (verify crank sensor color: black = 24x, gray = 58x).",
    },
    "lt_gen5": {
        "label": "GM LT / Port-Converted Gen V",
        "firing_order": "1-8-7-2-6-5-4-3",
        "base_na_wot_spark": 25.0,
        "ve_efficiency_bias": 1.05,
        "iac_type": "DBW / LS Stepper (port conversion)",
        "wizard_hint": "58x crank + 4x cam (verify port injector configuration & cam phaser lock).",
    },
    "sbf_windsor": {
        "label": "Ford Small Block Windsor (302 / 347 / 351W / 408)",
        "firing_order": "1-3-7-2-6-5-4-8 (HO / 351W) or 1-5-4-2-6-3-7-8 (early)",
        "base_na_wot_spark": 31.0,
        "ve_efficiency_bias": 0.98,
        "iac_type": "Ford 2-wire PWM IAC (300 Hz)",
        "wizard_hint": "Verify SBF HO (1-3-7-2-6-5-4-8) vs early firing order and locked TFI/Dual-Sync static timing.",
    },
    "sbc": {
        "label": "GM Small Block Chevy (350 / 383 / 400)",
        "firing_order": "1-8-4-3-6-5-7-2",
        "base_na_wot_spark": 32.0,
        "ve_efficiency_bias": 0.97,
        "iac_type": "GM Stepper IAC (4-wire)",
        "wizard_hint": "Lock distributor mechanical/vacuum advance; verify static timing at 15° BTDC before driving.",
    },
    "bbc": {
        "label": "GM Big Block Chevy (454 / 496 / 540+)",
        "firing_order": "1-8-4-3-6-5-7-2",
        "base_na_wot_spark": 31.0,
        "ve_efficiency_bias": 0.98,
        "iac_type": "GM Stepper IAC (4-wire)",
        "wizard_hint": "Verify crank trigger / Hyperspark phasing and high-flow fuel supply line sizing.",
    },
    "coyote": {
        "label": "Ford Coyote 5.0L DOHC",
        "firing_order": "1-5-4-8-6-3-7-2",
        "base_na_wot_spark": 25.5,
        "ve_efficiency_bias": 1.06,
        "iac_type": "Drive-By-Wire (Terminator X MAX)",
        "wizard_hint": "Select Coyote Ti-VCT profile; verify DBW pedal calibration before cranking.",
    },
    "hemi_gen3": {
        "label": "Mopar Gen III Hemi (5.7 / 6.1 / 6.4)",
        "firing_order": "1-8-4-3-6-5-7-2",
        "base_na_wot_spark": 25.0,
        "ve_efficiency_bias": 1.04,
        "iac_type": "Drive-By-Wire (Terminator X MAX)",
        "wizard_hint": "Select Gen III Hemi 58x/32x profile; confirm dual-plug coil dwell (2.8–3.2 ms).",
    },
    "custom": {
        "label": "Custom / Universal EFI Engine",
        "firing_order": "Verify OEM firing order",
        "base_na_wot_spark": 28.0,
        "ve_efficiency_bias": 1.00,
        "iac_type": "Verify Stepper vs PWM IAC",
        "wizard_hint": "Configure Custom Crank/Cam trigger teeth, inductive delay, and static timing check.",
    },
}

CAM_META: Dict[str, Dict[str, Any]] = {
    "stock": {
        "label": "Stock / Tow Cam (Smooth Idle, High Vacuum)",
        "peak_ve_na": 86.0,
        "peak_rpm_ratio": 0.68,
        "idle_ve_factor": 0.56,
        "idle_spark": 16.0,
        "hot_idle_rpm": 725,
        "idle_afr_offset": 0.0,
        "hp_per_cid": 1.05,
        "iac_hot_park": 22,
    },
    "mild_street": {
        "label": "Mild Street Cam (Light Lope, 14–17 inHg Vac)",
        "peak_ve_na": 92.0,
        "peak_rpm_ratio": 0.74,
        "idle_ve_factor": 0.50,
        "idle_spark": 19.0,
        "hot_idle_rpm": 825,
        "idle_afr_offset": -0.2,
        "hp_per_cid": 1.25,
        "iac_hot_park": 28,
    },
    "stage2_choppy": {
        "label": "Stage 2 / Choppy Street-Strip Cam (10–13 inHg Vac)",
        "peak_ve_na": 97.0,
        "peak_rpm_ratio": 0.79,
        "idle_ve_factor": 0.44,
        "idle_spark": 22.0,
        "hot_idle_rpm": 925,
        "idle_afr_offset": -0.5,
        "hp_per_cid": 1.42,
        "iac_hot_park": 35,
    },
    "aggressive_race": {
        "label": "Aggressive Race / High-Overlap Cam (<10 inHg Vac)",
        "peak_ve_na": 102.0,
        "peak_rpm_ratio": 0.84,
        "idle_ve_factor": 0.40,
        "idle_spark": 24.0,
        "hot_idle_rpm": 1050,
        "idle_afr_offset": -0.7,
        "hp_per_cid": 1.62,
        "iac_hot_park": 42,
    },
}

FUEL_META: Dict[str, Dict[str, Any]] = {
    "pump_87": {
        "label": "87 Octane Regular Unleaded",
        "stoich": 14.7,
        "spark_offset": -4.0,
        "boost_retard_per_psi": 1.60,
        "bsfc_na": 0.50,
        "bsfc_boost": 0.64,
        "cold_crank_mult": 1.00,
        "wot_na_afr": 12.6,
        "wot_boost_afr": 11.2,
    },
    "pump_91": {
        "label": "91 Octane Premium Pump Gas",
        "stoich": 14.7,
        "spark_offset": -1.5,
        "boost_retard_per_psi": 1.15,
        "bsfc_na": 0.50,
        "bsfc_boost": 0.62,
        "cold_crank_mult": 1.00,
        "wot_na_afr": 12.6,
        "wot_boost_afr": 11.3,
    },
    "pump_93": {
        "label": "93 Octane Premium Pump Gas",
        "stoich": 14.7,
        "spark_offset": 0.0,
        "boost_retard_per_psi": 1.00,
        "bsfc_na": 0.50,
        "bsfc_boost": 0.62,
        "cold_crank_mult": 1.00,
        "wot_na_afr": 12.6,
        "wot_boost_afr": 11.4,
    },
    "e85": {
        "label": "E85 / Flex Ethanol (Gas-Scale AFR Display)",
        "stoich": 9.8,
        "spark_offset": 2.0,
        "boost_retard_per_psi": 0.55,
        "bsfc_na": 0.68,
        "bsfc_boost": 0.82,
        "cold_crank_mult": 1.35,
        "wot_na_afr": 12.5,
        "wot_boost_afr": 11.5,
    },
    "race_110": {
        "label": "110+ Octane Race Fuel (C16 / Q16)",
        "stoich": 14.7,
        "spark_offset": 2.5,
        "boost_retard_per_psi": 0.60,
        "bsfc_na": 0.50,
        "bsfc_boost": 0.62,
        "cold_crank_mult": 1.05,
        "wot_na_afr": 12.6,
        "wot_boost_afr": 11.5,
    },
}

STARTER_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "ls_na_street",
        "name": "NA Cammed 5.3 / 6.0 LS Street",
        "description": "Mild/Stage-2 NA LS, 93 pump gas, 42 lb/hr injectors, 1-Bar MAP, 4L60E",
        "spec": asdict(StartupBuildSpec(
            build_name="NA Cammed 6.0L LS Street",
            engine_family="ls_gen3_4",
            cylinders=8,
            displacement_cid=364.0,
            compression_ratio=10.2,
            head_material="aluminum",
            cam_profile="mild_street",
            redline_rpm=6600,
            aspiration="na",
            target_boost_psi=0.0,
            intercooler="none",
            map_sensor_bar=1.0,
            fuel_type="pump_93",
            injector_lb_hr=42.0,
            injector_rated_psi=43.5,
            base_fuel_psi=58.0,
            boost_referenced_fpr=False,
            ignition_trigger="ls_24x",
            transmission="4l60e",
            converter_stall_rpm=3000,
            rear_gear=3.73,
            tire_diameter_in=27.0,
        )),
    },
    {
        "id": "ls_turbo_pump",
        "name": "Turbo 4.8 / 5.3 LS (Pump 93)",
        "description": "Stage 2 cam, 14 PSI turbo, 80 lb/hr injectors, 3-Bar MAP, 4L80E",
        "spec": asdict(StartupBuildSpec(
            build_name="Turbo 5.3L LS Street/Strip (93)",
            engine_family="ls_gen3_4",
            cylinders=8,
            displacement_cid=325.0,
            compression_ratio=9.5,
            head_material="aluminum",
            cam_profile="stage2_choppy",
            redline_rpm=6800,
            aspiration="turbo",
            target_boost_psi=14.0,
            intercooler="air_to_air",
            map_sensor_bar=3.0,
            fuel_type="pump_93",
            injector_lb_hr=80.0,
            injector_rated_psi=43.5,
            base_fuel_psi=58.0,
            boost_referenced_fpr=True,
            ignition_trigger="ls_24x",
            transmission="4l80e",
            converter_stall_rpm=3400,
            rear_gear=3.42,
            tire_diameter_in=28.0,
        )),
    },
    {
        "id": "ls_turbo_e85",
        "name": "Turbo LS on E85 (High Boost)",
        "description": "20 PSI turbo, E85 ethanol, 120 lb/hr injectors, 3-Bar MAP, TH400",
        "spec": asdict(StartupBuildSpec(
            build_name="Turbo 5.3L LS E85 Drag",
            engine_family="ls_gen3_4",
            cylinders=8,
            displacement_cid=325.0,
            compression_ratio=9.6,
            head_material="aluminum",
            cam_profile="stage2_choppy",
            redline_rpm=7000,
            aspiration="turbo",
            target_boost_psi=20.0,
            intercooler="air_to_air",
            map_sensor_bar=3.0,
            fuel_type="e85",
            injector_lb_hr=120.0,
            injector_rated_psi=43.5,
            base_fuel_psi=58.0,
            boost_referenced_fpr=True,
            ignition_trigger="ls_24x",
            transmission="non_ecu_auto",
            converter_stall_rpm=3800,
            rear_gear=3.55,
            tire_diameter_in=28.0,
        )),
    },
    {
        "id": "sbf_347_street",
        "name": "Ford 302 / 347 Windsor NA",
        "description": "Aluminum heads, choppy cam, 93 pump gas, 36 lb/hr, 5-speed manual",
        "spec": asdict(StartupBuildSpec(
            build_name="347 Stroker Windsor Street",
            engine_family="sbf_windsor",
            cylinders=8,
            displacement_cid=347.0,
            compression_ratio=10.3,
            head_material="aluminum",
            cam_profile="stage2_choppy",
            redline_rpm=6500,
            aspiration="na",
            target_boost_psi=0.0,
            intercooler="none",
            map_sensor_bar=1.0,
            fuel_type="pump_93",
            injector_lb_hr=36.0,
            injector_rated_psi=43.5,
            base_fuel_psi=43.5,
            boost_referenced_fpr=False,
            ignition_trigger="tfi_hei",
            transmission="manual",
            converter_stall_rpm=2400,
            rear_gear=3.73,
            tire_diameter_in=26.0,
        )),
    },
    {
        "id": "sbc_383_blower",
        "name": "SBC 383 ProCharger / Blower",
        "description": "Centrifugal supercharger @ 10 PSI, 93 pump gas, 60 lb/hr, 2-Bar MAP",
        "spec": asdict(StartupBuildSpec(
            build_name="SBC 383 Supercharged Street",
            engine_family="sbc",
            cylinders=8,
            displacement_cid=383.0,
            compression_ratio=9.2,
            head_material="aluminum",
            cam_profile="mild_street",
            redline_rpm=6200,
            aspiration="supercharger_centri",
            target_boost_psi=10.0,
            intercooler="air_to_air",
            map_sensor_bar=2.0,
            fuel_type="pump_93",
            injector_lb_hr=60.0,
            injector_rated_psi=43.5,
            base_fuel_psi=43.5,
            boost_referenced_fpr=True,
            ignition_trigger="mag_distributor",
            transmission="non_ecu_auto",
            converter_stall_rpm=3000,
            rear_gear=3.55,
            tire_diameter_in=27.0,
        )),
    },
]


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _linspace_int(lo: float, hi: float, count: int, step: int = 1) -> List[int]:
    if count <= 1:
        return [int(round(lo))]
    out: List[int] = []
    for i in range(count):
        raw = lo + (hi - lo) * (i / (count - 1))
        val = int(round(raw / step) * step)
        if out and val <= out[-1]:
            val = out[-1] + step
        out.append(val)
    return out


def build_rpm_axis(redline_rpm: int) -> List[int]:
    """Build a smooth 16-breakpoint RPM axis from 500 RPM to redline + headroom."""
    top_rpm = int(round(_clamp(redline_rpm + 400, 5400, 9000) / 100.0) * 100)
    # Dense idle/low-RPM spacing (500, 750, 1000, 1300) then linear to top_rpm
    low = [500, 750, 1000, 1300]
    upper = _linspace_int(1700, top_rpm, 12, step=100)
    axis = low + upper
    # Ensure strictly increasing
    for i in range(1, len(axis)):
        if axis[i] <= axis[i - 1]:
            axis[i] = axis[i - 1] + 100
    return axis


def build_map_axis(aspiration: str, target_boost_psi: float, map_sensor_bar: float) -> List[int]:
    """Build a 16-breakpoint ascending MAP (kPa) axis tailored to NA or boosted operation."""
    is_boosted = aspiration != "na" and target_boost_psi > 0.5
    if not is_boosted:
        return [20, 26, 32, 38, 44, 50, 56, 62, 68, 74, 80, 86, 92, 97, 102, 105]

    needed_kpa = 101.3 + (target_boost_psi + 4.0) * 6.89476
    sensor_cap_kpa = max(160.0, map_sensor_bar * 100.0 - 5.0)
    top_kpa = int(round(_clamp(min(needed_kpa, sensor_cap_kpa), 150.0, 460.0) / 5.0) * 5)

    # 8 vacuum/atmospheric rows for crisp idle/cruise + 8 boost rows up to top_kpa
    vac_rows = [25, 35, 45, 55, 65, 75, 88, 100]
    first_boost = min(115, max(108, int(round((100 + top_kpa) / 9.0))))
    boost_rows = _linspace_int(first_boost, top_kpa, 8, step=5)
    axis = vac_rows + boost_rows
    for i in range(1, len(axis)):
        if axis[i] <= axis[i - 1]:
            axis[i] = axis[i - 1] + 5
    return axis


def resample_2d_table(
    src_map: List[float],
    src_rpm: List[float],
    src_table: List[List[float]],
    dst_map: List[float],
    dst_rpm: List[float],
) -> List[List[float]]:
    """
    Bilinearly resample a 16x16 [MAP][RPM] table from (src_map, src_rpm) onto (dst_map, dst_rpm).
    Handles both ascending and descending axes cleanly with boundary clamping.
    """
    if not src_map or not src_rpm or not src_table:
        return [[0.0 for _ in dst_rpm] for _ in dst_map]

    # Sort source axes ascending for clean bilinear lookup
    m_pairs = sorted(enumerate(src_map), key=lambda x: x[1])
    r_pairs = sorted(enumerate(src_rpm), key=lambda x: x[1])
    sm = [p[1] for p in m_pairs]
    sr = [p[1] for p in r_pairs]
    grid = [[float(src_table[mi][ri]) for ri, _ in r_pairs] for mi, _ in m_pairs]

    def _bracket(axis: List[float], val: float) -> Tuple[int, int, float]:
        if val <= axis[0]:
            return 0, 0, 0.0
        if val >= axis[-1]:
            last = len(axis) - 1
            return last, last, 0.0
        for idx in range(len(axis) - 1):
            a, b = axis[idx], axis[idx + 1]
            if a <= val <= b:
                span = b - a
                t = (val - a) / span if span > 1e-9 else 0.0
                return idx, idx + 1, t
        last = len(axis) - 1
        return last, last, 0.0

    out: List[List[float]] = []
    for dm in dst_map:
        m0, m1, tm = _bracket(sm, float(dm))
        row: List[float] = []
        for dr in dst_rpm:
            r0, r1, tr = _bracket(sr, float(dr))
            v00 = grid[m0][r0]
            v01 = grid[m0][r1]
            v10 = grid[m1][r0]
            v11 = grid[m1][r1]
            v0 = v00 + (v01 - v00) * tr
            v1 = v10 + (v11 - v10) * tr
            row.append(round(v0 + (v1 - v0) * tm, 1))
        out.append(row)
    return out


def _format_holley_tsv(table_asc: List[List[float]]) -> str:
    """Format a 16x16 table (MAP ascending internally -> MAP descending for Holley Ctrl+V paste)."""
    lines = ["\t".join(f"{val:.1f}" for val in table_asc[m]) for m in range(15, -1, -1)]
    return "\n".join(lines)


def _normalize_spec(raw: Dict[str, Any]) -> StartupBuildSpec:
    defaults = StartupBuildSpec()
    aspiration = str(raw.get("aspiration") or defaults.aspiration).lower()
    if aspiration not in ("na", "turbo", "supercharger_centri", "supercharger_pd"):
        aspiration = "na"

    target_boost = float(raw.get("target_boost_psi", defaults.target_boost_psi))
    if aspiration == "na":
        target_boost = 0.0
    else:
        target_boost = _clamp(target_boost, 1.0, 40.0)

    map_bar = float(raw.get("map_sensor_bar", defaults.map_sensor_bar))
    if map_bar not in (1.0, 2.0, 3.0, 4.0, 5.0):
        map_bar = 3.0 if target_boost > 14.0 else (2.0 if target_boost > 0 else 1.0)

    engine_family = str(raw.get("engine_family") or defaults.engine_family).lower()
    if engine_family not in ENGINE_FAMILY_META:
        engine_family = "custom"

    cam_profile = str(raw.get("cam_profile") or defaults.cam_profile).lower()
    if cam_profile not in CAM_META:
        cam_profile = "mild_street"

    fuel_type = str(raw.get("fuel_type") or defaults.fuel_type).lower()
    if fuel_type not in FUEL_META:
        fuel_type = "pump_93"

    head_material = str(raw.get("head_material") or defaults.head_material).lower()
    if head_material not in ("aluminum", "iron"):
        head_material = "aluminum"

    intercooler = str(raw.get("intercooler") or defaults.intercooler).lower()
    if intercooler not in ("none", "air_to_air", "air_to_water"):
        intercooler = "none" if aspiration == "na" else "air_to_air"

    transmission = str(raw.get("transmission") or defaults.transmission).lower()
    if transmission not in ("manual", "non_ecu_auto", "4l60e", "4l80e"):
        transmission = "manual"

    ignition_trigger = str(raw.get("ignition_trigger") or defaults.ignition_trigger).lower()
    if ignition_trigger not in ("ls_24x", "ls_58x", "crank_hall", "mag_distributor", "tfi_hei"):
        ignition_trigger = "ls_24x"

    return StartupBuildSpec(
        build_name=str(raw.get("build_name") or defaults.build_name).strip()[:80] or defaults.build_name,
        engine_family=engine_family,
        cylinders=int(_clamp(int(raw.get("cylinders", defaults.cylinders)), 4, 12)),
        displacement_cid=round(_clamp(float(raw.get("displacement_cid", defaults.displacement_cid)), 60.0, 750.0), 1),
        compression_ratio=round(_clamp(float(raw.get("compression_ratio", defaults.compression_ratio)), 7.0, 14.5), 1),
        head_material=head_material,
        cam_profile=cam_profile,
        redline_rpm=int(_clamp(int(raw.get("redline_rpm", defaults.redline_rpm)), 4800, 8800)),
        aspiration=aspiration,
        target_boost_psi=round(target_boost, 1),
        intercooler=intercooler,
        map_sensor_bar=map_bar,
        fuel_type=fuel_type,
        injector_lb_hr=round(_clamp(float(raw.get("injector_lb_hr", defaults.injector_lb_hr)), 14.0, 260.0), 1),
        injector_rated_psi=round(_clamp(float(raw.get("injector_rated_psi", defaults.injector_rated_psi)), 30.0, 75.0), 1),
        base_fuel_psi=round(_clamp(float(raw.get("base_fuel_psi", defaults.base_fuel_psi)), 30.0, 85.0), 1),
        boost_referenced_fpr=bool(raw.get("boost_referenced_fpr", defaults.boost_referenced_fpr)),
        ignition_trigger=ignition_trigger,
        transmission=transmission,
        converter_stall_rpm=int(_clamp(int(raw.get("converter_stall_rpm", defaults.converter_stall_rpm)), 1600, 5800)),
        rear_gear=round(_clamp(float(raw.get("rear_gear", defaults.rear_gear)), 2.4, 5.5), 2),
        tire_diameter_in=round(_clamp(float(raw.get("tire_diameter_in", defaults.tire_diameter_in)), 22.0, 36.0), 1),
    )


def generate_startup_tune(raw_spec: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate a complete, conservative Terminator X / X MAX startup calibration package
    from engine/drivetrain specifications.
    """
    spec = _normalize_spec(raw_spec)
    fam = ENGINE_FAMILY_META[spec.engine_family]
    cam = CAM_META[spec.cam_profile]
    fuel = FUEL_META[spec.fuel_type]

    is_boosted = spec.aspiration != "na" and spec.target_boost_psi > 0.5
    rpm_axis = build_rpm_axis(spec.redline_rpm)
    map_axis = build_map_axis(spec.aspiration, spec.target_boost_psi, spec.map_sensor_bar)

    # ── 1. Engineering Calculations (HP, Effective Injector Flow, IDC%, MAP) ──
    cr_factor = 1.0 + (spec.compression_ratio - 9.5) * 0.03
    head_factor = 1.0 if spec.head_material == "aluminum" else 0.94
    na_hp = spec.displacement_cid * cam["hp_per_cid"] * fam["ve_efficiency_bias"] * cr_factor * head_factor
    boost_mult = (1.0 + (spec.target_boost_psi / 14.7) * 0.88) if is_boosted else 1.0
    e85_mult = 1.04 if spec.fuel_type == "e85" else 1.0
    est_flywheel_hp = round(na_hp * boost_mult * e85_mult)

    effective_base_inj = spec.injector_lb_hr * math.sqrt(spec.base_fuel_psi / spec.injector_rated_psi)
    if is_boosted and not spec.boost_referenced_fpr:
        eff_diff_psi = max(15.0, spec.base_fuel_psi - spec.target_boost_psi)
        effective_boost_inj = spec.injector_lb_hr * math.sqrt(eff_diff_psi / spec.injector_rated_psi)
    else:
        effective_boost_inj = effective_base_inj

    bsfc = fuel["bsfc_boost"] if is_boosted else fuel["bsfc_na"]
    required_total_lb_hr = est_flywheel_hp * bsfc
    total_inj_capacity_lb_hr = spec.cylinders * effective_boost_inj
    est_peak_idc_pct = round((required_total_lb_hr / max(total_inj_capacity_lb_hr, 1.0)) * 100.0, 1)

    max_needed_kpa = round(101.3 + spec.target_boost_psi * 6.89476, 1)
    map_sensor_max_kpa = round(spec.map_sensor_bar * 100.0, 1)
    recommended_map_bar = 1.0 if not is_boosted else (
        2.0 if max_needed_kpa <= 195 else (3.0 if max_needed_kpa <= 295 else (4.0 if max_needed_kpa <= 395 else 5.0))
    )

    # ── 2. Safety & Hardware Preflight Warnings ───────────────────────────────
    warnings: List[Dict[str, str]] = []
    if est_peak_idc_pct >= 90.0:
        min_inj_80 = math.ceil((required_total_lb_hr / (spec.cylinders * 0.80)) / math.sqrt(spec.base_fuel_psi / spec.injector_rated_psi))
        warnings.append({
            "level": "critical",
            "title": f"Injectors Undersized ({est_peak_idc_pct:.0f}% Est. Peak IDC)",
            "detail": (
                f"At ~{est_flywheel_hp} FWHP on {fuel['label']}, {spec.cylinders}× {spec.injector_lb_hr:.0f} lb/hr "
                f"injectors ({effective_boost_inj:.1f} lb/hr effective) will exceed safe 85% duty cycle. "
                f"Upgrade to ≥ {min_inj_80} lb/hr injectors or lower boost target before WOT pulls."
            ),
        })
    elif est_peak_idc_pct >= 80.0:
        warnings.append({
            "level": "warning",
            "title": f"High Injector Duty Margin ({est_peak_idc_pct:.0f}% Est. IDC)",
            "detail": "Injectors are near the 80–85% recommended ceiling at peak boost. Monitor IDC% closely on first pulls.",
        })

    if is_boosted and max_needed_kpa > (map_sensor_max_kpa - 5.0):
        warnings.append({
            "level": "critical",
            "title": f"MAP Sensor Too Small ({spec.map_sensor_bar:.0f}-Bar vs {spec.target_boost_psi:.0f} PSI Boost)",
            "detail": (
                f"{spec.target_boost_psi:.0f} PSI boost reaches ~{max_needed_kpa:.0f} kPa, exceeding a "
                f"{spec.map_sensor_bar:.0f}-Bar sensor ({map_sensor_max_kpa:.0f} kPa max). "
                f"Install a {recommended_map_bar:.0f}-Bar MAP sensor before building boost."
            ),
        })

    if is_boosted and not spec.boost_referenced_fpr:
        warnings.append({
            "level": "warning",
            "title": "Non-Boost-Referenced Fuel Pressure Regulator",
            "detail": (
                "Under boost, manifold pressure pushes against the injector tip and reduces differential rail pressure. "
                "A 1:1 boost-referenced FPR is strongly recommended for consistent high-boost VE tuning."
            ),
        })

    if is_boosted and spec.fuel_type == "pump_87":
        warnings.append({
            "level": "critical",
            "title": "Do NOT Run Boost on 87 Octane",
            "detail": "87 octane has severe detonation risk under forced induction. Switch to 91/93+ octane or E85 before entering boost.",
        })
    elif is_boosted and spec.fuel_type in ("pump_91", "pump_93") and (
        spec.target_boost_psi >= 15.0 or (spec.compression_ratio >= 10.2 and spec.target_boost_psi >= 10.0)
    ):
        warnings.append({
            "level": "warning",
            "title": f"Aggressive Boost/Compression for {fuel['label']}",
            "detail": (
                f"{spec.target_boost_psi:.0f} PSI with {spec.compression_ratio:.1f}:1 CR on pump gas leaves thin knock margin. "
                "Startup timing is pulled heavily for safety; consider E85 or meth injection for full power."
            ),
        })

    if is_boosted and spec.intercooler == "none" and spec.target_boost_psi >= 7.0:
        warnings.append({
            "level": "warning",
            "title": "No Intercooler Above 7 PSI Boost",
            "detail": "High intake air temperatures (MAT > 165°F) increase knock sensitivity. Extra timing retard has been applied.",
        })

    if not warnings:
        warnings.append({
            "level": "info",
            "title": "Hardware Sizing Looks Healthy for Safe First-Fire",
            "detail": (
                f"Est. ~{est_flywheel_hp} FWHP • {est_peak_idc_pct:.1f}% est. peak IDC • "
                f"MAP sensor headroom verified ({spec.map_sensor_bar:.0f}-Bar)."
            ),
        })

    # ── 3. Generate 16×16 Base Fuel VE, Base Spark Timing & Target AFR ────────
    peak_rpm = spec.redline_rpm * cam["peak_rpm_ratio"]
    peak_ve = cam["peak_ve_na"] * fam["ve_efficiency_bias"]

    # Base NA WOT spark calculation (conservative first-fire margin = -2.0 deg)
    base_wot_spark = fam["base_na_wot_spark"] + fuel["spark_offset"] - 2.0
    if spec.head_material == "iron":
        base_wot_spark -= 2.0
    if spec.compression_ratio > 10.0:
        base_wot_spark -= (spec.compression_ratio - 10.0) * 1.5
    elif spec.compression_ratio < 9.0:
        base_wot_spark += (9.0 - spec.compression_ratio) * 0.8
    base_wot_spark = _clamp(base_wot_spark, 16.0, 32.0)

    retard_per_psi = fuel["boost_retard_per_psi"]
    if spec.intercooler == "none":
        retard_per_psi += 0.35
    elif spec.intercooler == "air_to_water":
        retard_per_psi = max(0.45, retard_per_psi - 0.08)

    ve_table: List[List[float]] = []
    spark_table: List[List[float]] = []
    afr_table: List[List[float]] = []

    for m_kpa in map_axis:
        ve_row: List[float] = []
        spark_row: List[float] = []
        afr_row: List[float] = []
        boost_psi = max(0.0, (m_kpa - 101.325) * 0.145038)

        for rpm in rpm_axis:
            # --- VE% Calculation ---
            # Smooth bell curve around torque/VE peak RPM
            rpm_delta = (rpm - peak_rpm) / max(1800.0, spec.redline_rpm * 0.62)
            rpm_shape = max(0.54, 1.0 - 0.38 * (rpm_delta ** 2))
            if rpm < 1400:
                idle_blend = _clamp((1400.0 - rpm) / 900.0, 0.0, 1.0)
                rpm_shape = rpm_shape * (1.0 - idle_blend) + cam["idle_ve_factor"] * idle_blend

            # Load (MAP) pumping efficiency curve
            if m_kpa <= 100:
                load_norm = _clamp((m_kpa - 20.0) / 80.0, 0.0, 1.0)
                load_shape = 0.48 + 0.52 * (load_norm ** 0.78)
                safe_rich_buf = 1.03 + 0.04 * load_norm  # +3% vac to +7% WOT safe-rich
            else:
                # Boosted VE stays flat or climbs slightly (+2–5%) plus +8% first-fire rich safety buffer
                boost_norm = _clamp(boost_psi / 25.0, 0.0, 1.0)
                load_shape = 1.0 + 0.05 * boost_norm
                safe_rich_buf = 1.08
                if spec.aspiration == "supercharger_pd":
                    # PD blower builds strong low-RPM airflow
                    load_shape *= 1.03

            # Non-boost-referenced FPR needs higher VE numbers to compensate for lower rail delta
            fpr_comp = 1.0
            if is_boosted and not spec.boost_referenced_fpr and boost_psi > 0.5:
                eff_p = max(18.0, spec.base_fuel_psi - boost_psi)
                fpr_comp = math.sqrt(spec.base_fuel_psi / eff_p)

            ve_val = _clamp(peak_ve * rpm_shape * load_shape * safe_rich_buf * fpr_comp, 22.0, 128.0)
            ve_row.append(round(ve_val, 1))

            # --- Base Spark Timing Calculation (deg BTDC) ---
            if rpm <= 1100 and m_kpa <= 80:
                # Stable idle pocket
                spk = cam["idle_spark"] + (1.5 if m_kpa < 50 else 0.0)
            else:
                # RPM advance ramp: lower timing at low RPM/high load to prevent lugging knock, full by 3200 RPM
                rpm_adv_factor = _clamp((rpm - 1000.0) / 2200.0, 0.0, 1.0)
                wot_at_rpm = (cam["idle_spark"] - 2.0) * (1.0 - rpm_adv_factor) + base_wot_spark * rpm_adv_factor

                if m_kpa <= 100:
                    # Vacuum advance in cruise/light load
                    vac_norm = _clamp((95.0 - m_kpa) / 60.0, 0.0, 1.0)
                    vac_advance = vac_norm * 10.5 * _clamp((rpm - 900.0) / 1400.0, 0.25, 1.0)
                    spk = wot_at_rpm + vac_advance
                else:
                    # Boost retard ramp
                    spk = wot_at_rpm - (boost_psi * retard_per_psi)
                    # Slight extra high-RPM stability taper under boost
                    if rpm > spec.redline_rpm * 0.85:
                        spk -= 0.5

            spk = _clamp(spk, 6.0, 38.0)
            spark_row.append(round(spk, 1))

            # --- Target AFR (Gas-Scale) Calculation ---
            if m_kpa <= 60:
                afr = 14.5 if rpm >= 1400 else (14.2 + cam["idle_afr_offset"])
            elif m_kpa <= 85:
                t = (m_kpa - 60.0) / 25.0
                base_cruise = 14.4 if rpm >= 1400 else (14.1 + cam["idle_afr_offset"])
                afr = base_cruise + (13.3 - base_cruise) * t
            elif m_kpa <= 105:
                t = (m_kpa - 85.0) / 20.0
                afr = 13.3 + (fuel["wot_na_afr"] - 13.3) * t
            else:
                t = _clamp(boost_psi / 16.0, 0.0, 1.0)
                afr = (fuel["wot_na_afr"] - 0.5) + (fuel["wot_boost_afr"] - (fuel["wot_na_afr"] - 0.5)) * t

            afr_row.append(round(_clamp(afr, 10.8, 14.8), 1))

        ve_table.append(ve_row)
        spark_table.append(spark_row)
        afr_table.append(afr_row)

    # ── 4. Cold-Start, Cranking & Idle Schedule (vs Coolant Temp) ─────────────
    hot_idle = cam["hot_idle_rpm"]
    if spec.transmission in ("4l60e", "4l80e", "non_ecu_auto") and spec.converter_stall_rpm >= 3400:
        hot_idle += 50  # slightly higher hot idle helps high-stall converters stay crisp in gear

    cold_mult = fuel["cold_crank_mult"]
    warmup_schedule = [
        {
            "ect_f": 0,
            "target_idle_rpm": hot_idle + 350,
            "cranking_fuel_pct": round(240 * cold_mult),
            "afterstart_enrich_pct": round(55 * cold_mult),
            "iac_park_pct": min(95, cam["iac_hot_park"] + 48),
        },
        {
            "ect_f": 40,
            "target_idle_rpm": hot_idle + 275,
            "cranking_fuel_pct": round(185 * cold_mult),
            "afterstart_enrich_pct": round(40 * cold_mult),
            "iac_park_pct": min(90, cam["iac_hot_park"] + 34),
        },
        {
            "ect_f": 80,
            "target_idle_rpm": hot_idle + 175,
            "cranking_fuel_pct": round(135 * cold_mult),
            "afterstart_enrich_pct": round(25 * cold_mult),
            "iac_park_pct": min(80, cam["iac_hot_park"] + 20),
        },
        {
            "ect_f": 120,
            "target_idle_rpm": hot_idle + 100,
            "cranking_fuel_pct": round(112 * cold_mult),
            "afterstart_enrich_pct": round(15 * cold_mult),
            "iac_park_pct": min(65, cam["iac_hot_park"] + 10),
        },
        {
            "ect_f": 160,
            "target_idle_rpm": hot_idle + 25,
            "cranking_fuel_pct": round(100 * cold_mult),
            "afterstart_enrich_pct": round(8 * cold_mult),
            "iac_park_pct": cam["iac_hot_park"] + 3,
        },
        {
            "ect_f": 190,
            "target_idle_rpm": hot_idle,
            "cranking_fuel_pct": round(95 * cold_mult),
            "afterstart_enrich_pct": round(5 * cold_mult),
            "iac_park_pct": cam["iac_hot_park"],
        },
    ]

    # ── 5. Transmission & Shift Baseline (4L60E / 4L80E) ─────────────────────
    def _mph_at_rpm(rpm_val: float, gear_ratio: float) -> int:
        # MPH = (RPM * TireDia) / (Gear * RearGear * 336)
        return max(10, int(round((rpm_val * spec.tire_diameter_in) / (gear_ratio * spec.rear_gear * 336.0))))

    wot_shift_rpm = max(4800, spec.redline_rpm - 300)
    if spec.transmission == "4l80e":
        # 4L80E ratios: 2.48 / 1.48 / 1.00 / 0.75
        trans_notes = {
            "type": "GM 4L80E (Terminator X MAX Electronic Control)",
            "wot_1_2": f"{wot_shift_rpm} RPM (~{_mph_at_rpm(wot_shift_rpm, 2.48)} MPH)",
            "wot_2_3": f"{wot_shift_rpm} RPM (~{_mph_at_rpm(wot_shift_rpm, 1.48)} MPH)",
            "wot_3_4": f"{wot_shift_rpm - 200} RPM (~{_mph_at_rpm(wot_shift_rpm - 200, 1.00)} MPH)",
            "tcc_lockup": f"Lock 4th cruise ≥ {max(42, _mph_at_rpm(1850, 0.75))} MPH (keep unlocked below stall {spec.converter_stall_rpm} RPM)",
            "guidance": "Start with 100% WOT line pressure & mild shift firmness. Keep shift RPM 300–400 RPM below rev limiter to avoid hitting limiter before shift completes.",
        }
    elif spec.transmission == "4l60e":
        # 4L60E ratios: 3.06 / 1.63 / 1.00 / 0.70
        trans_notes = {
            "type": "GM 4L60E (Terminator X MAX Electronic Control)",
            "wot_1_2": f"{wot_shift_rpm} RPM (~{_mph_at_rpm(wot_shift_rpm, 3.06)} MPH)",
            "wot_2_3": f"{wot_shift_rpm} RPM (~{_mph_at_rpm(wot_shift_rpm, 1.63)} MPH)",
            "wot_3_4": "Disable WOT 3→4 shift (protect 3-4 clutch pack; shift in 3rd)",
            "tcc_lockup": f"Lock 4th cruise ≥ {max(45, _mph_at_rpm(1850, 0.70))} MPH (disable WOT lockup unless multi-disc billet converter)",
            "guidance": "Avoid WOT 3→4 shifts on 4L60E. Verify VSS pulse count matches tire/gear before highway testing.",
        }
    elif spec.transmission == "non_ecu_auto":
        trans_notes = {
            "type": f"Non-ECU Automatic (TH350 / TH400 / Powerglide • {spec.converter_stall_rpm} RPM Stall)",
            "wot_1_2": "Manual / hydraulic governor controlled",
            "wot_2_3": "Manual / hydraulic governor controlled",
            "wot_3_4": "N/A",
            "tcc_lockup": "None",
            "guidance": "Disable Transmission ICF in Terminator X. Add +50–75 RPM idle spark/IAC flare if engine dips when dropping into Drive.",
        }
    else:
        trans_notes = {
            "type": "Manual Transmission",
            "wot_1_2": "Driver controlled",
            "wot_2_3": "Driver controlled",
            "wot_3_4": "Driver controlled",
            "tcc_lockup": "N/A",
            "guidance": "Disable Transmission ICF. Set Decel Fuel Cutoff (DFCO) disabled during initial startup & street VE tuning.",
        }

    # ── 6. Terminator X V3 Wizard & First-Fire Setup Checklist ────────────────
    boost_cut_psi = round(spec.target_boost_psi + 3.0, 1) if is_boosted else 0.0
    wizard_checklist = [
        {
            "section": "1. System & Engine ICF",
            "items": [
                f"Engine: {fam['label']} — {spec.cylinders} cyl, {spec.displacement_cid:.0f} CID, Firing Order: {fam['firing_order']}",
                f"Rev Limiter: {spec.redline_rpm} RPM (soft/fuel cut recommended on boosted setups; spark cut only if no catalytic converters)",
                f"MAP Sensor: Configure {spec.map_sensor_bar:.0f}-Bar MAP ({map_sensor_max_kpa:.0f} kPa ceiling) — verify KOEO reads ~98–102 kPa (local baro)",
            ],
        },
        {
            "section": "2. Fuel & Injector ICF",
            "items": [
                f"Fuel Type: {fuel['label']} (Stoich {fuel['stoich']:.1f}; keep Target AFR table in Gasoline Scale if using standard Terminator X display)",
                f"Injectors: Enter {spec.injector_lb_hr:.1f} lb/hr @ {spec.injector_rated_psi:.1f} PSI rated → effective {effective_base_inj:.1f} lb/hr @ {spec.base_fuel_psi:.1f} PSI base rail",
                "Injector Off-Time (Deadtime): Select exact injector part # from Holley dropdown or paste manufacturer voltage-offset table",
                f"Fuel Pressure: Set regulator to {spec.base_fuel_psi:.1f} PSI with vacuum hose disconnected, then reconnect {'1:1 boost/vac reference' if spec.boost_referenced_fpr else 'fixed pressure reference'}",
            ],
        },
        {
            "section": "3. Ignition & Trigger ICF",
            "items": [
                f"Trigger Mode: {spec.ignition_trigger.upper()} — {fam['wizard_hint']}",
                "CRITICAL FIRST-FIRE CHECK: Lock static timing at 15° BTDC in Terminator X and verify with a timing light on cylinder #1 before driving",
                f"Boost Safety Cut: {'Set Overboost Fuel Cut at ' + str(boost_cut_psi) + ' PSI (' + str(round(101.3 + boost_cut_psi * 6.89476)) + ' kPa)' if is_boosted else 'N/A (Naturally Aspirated)'}",
            ],
        },
        {
            "section": "4. Closed Loop, Learn & Idle ICF",
            "items": [
                f"IAC Setup ({fam['iac_type']}): Warm engine to 170°F+, adjust throttle stop screw until IAC Position sits at 5–12% at {hot_idle} RPM hot idle, then re-run TPS Autoset!",
                "Closed Loop Compensation Limits: ±15% initial startup (narrow to ±10% once VE table is dialed in)",
                "Learn Limits: Enable Learn above 160°F ECT; keep Learn Compensation limits ±15% initially (disable Learn above 105 kPa once dialed in, or fold via Copilot)",
            ],
        },
    ]

    first_fire_steps = [
        "Run TPS Autoset (Key ON, Engine OFF) and verify coolant temp (CTS), air temp (MAT), and MAP (~100 kPa) read accurately.",
        f"Cycle fuel pump and verify static rail pressure holds steady at {spec.base_fuel_psi:.1f} PSI with zero leaks.",
        "Crank engine with spark plugs/fuel checked — confirm clean RPM sync (no crank errors) and oil pressure builds immediately.",
        f"Once warm (170°F+), adjust throttle blade screw until IAC settles at 5–12% at {hot_idle} RPM, then re-run TPS Autoset.",
        "Load this Startup Tune into Tuning Studio, connect your Holley USB-CAN cable, and gently cruise/log to trim the 16×16 VE map before any WOT pulls.",
    ]

    # Build display rows (MAP descending, matching Terminator X V3 2D view)
    rows_desc: List[Dict[str, Any]] = []
    for m_idx in range(15, -1, -1):
        m_kpa = map_axis[m_idx]
        rows_desc.append({
            "map_kpa": m_kpa,
            "boost_psig": round(max(0.0, (m_kpa - 101.325) * 0.145038), 1),
            "ve": ve_table[m_idx],
            "spark": spark_table[m_idx],
            "afr": afr_table[m_idx],
        })

    return {
        "status": "success",
        "spec": asdict(spec),
        "summary": {
            "engine_label": fam["label"],
            "cam_label": cam["label"],
            "fuel_label": fuel["label"],
            "est_flywheel_hp": est_flywheel_hp,
            "effective_injector_lb_hr": round(effective_boost_inj, 1),
            "required_fuel_lb_hr": round(required_total_lb_hr, 1),
            "est_peak_idc_pct": est_peak_idc_pct,
            "max_needed_kpa": max_needed_kpa,
            "recommended_map_bar": recommended_map_bar,
            "hot_idle_rpm": hot_idle,
            "idle_spark_deg": cam["idle_spark"],
            "na_wot_spark_deg": round(base_wot_spark, 1),
            "peak_boost_spark_deg": spark_table[-1][11],
            "safe_rich_margin_pct": 8 if is_boosted else 6,
        },
        "warnings": warnings,
        "rpm_axis": rpm_axis,
        "map_axis_asc": map_axis,
        "map_axis_desc": list(reversed(map_axis)),
        "ve_table_asc": ve_table,
        "spark_table_asc": spark_table,
        "afr_table_asc": afr_table,
        "rows_desc": rows_desc,
        "tsv": {
            "ve": _format_holley_tsv(ve_table),
            "spark": _format_holley_tsv(spark_table),
            "afr": _format_holley_tsv(afr_table),
            "rpm_axis": "\t".join(str(x) for x in rpm_axis),
            "map_axis_desc": "\t".join(str(x) for x in reversed(map_axis)),
        },
        "warmup_schedule": warmup_schedule,
        "transmission_baseline": trans_notes,
        "wizard_checklist": wizard_checklist,
        "first_fire_steps": first_fire_steps,
    }


def render_startup_guide_html(result: Dict[str, Any]) -> str:
    """Render a standalone printable HTML Startup Build Sheet & Calibration Tables guide."""
    spec = result["spec"]
    summary = result["summary"]
    rpm_axis = result["rpm_axis"]
    rows_desc = result["rows_desc"]

    def _render_table(title: str, key: str, unit: str = "") -> str:
        th_rpms = "".join(f"<th>{r}</th>" for r in rpm_axis)
        body = []
        for row in rows_desc:
            boost_lbl = f" ({row['boost_psig']}p)" if row["boost_psig"] > 0 else ""
            cells = "".join(f"<td>{v:.1f}{unit}</td>" for v in row[key])
            body.append(f"<tr><th>{row['map_kpa']}{boost_lbl}</th>{cells}</tr>")
        return (
            f"<h2>{html.escape(title)}</h2>"
            f"<table><thead><tr><th>MAP \\ RPM</th>{th_rpms}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody></table>"
        )

    warn_html = "".join(
        f"<li class='w-{html.escape(w['level'])}'><strong>{html.escape(w['title'])}:</strong> {html.escape(w['detail'])}</li>"
        for w in result["warnings"]
    )
    checklist_html = "".join(
        f"<h3>{html.escape(sec['section'])}</h3><ul>"
        + "".join(f"<li>{html.escape(item)}</li>" for item in sec["items"])
        + "</ul>"
        for sec in result["wizard_checklist"]
    )
    warmup_rows = "".join(
        f"<tr><td>{r['ect_f']}°F</td><td>{r['target_idle_rpm']} RPM</td>"
        f"<td>{r['cranking_fuel_pct']}%</td><td>+{r['afterstart_enrich_pct']}%</td>"
        f"<td>{r['iac_park_pct']}%</td></tr>"
        for r in result["warmup_schedule"]
    )
    steps_html = "".join(f"<li>{html.escape(s)}</li>" for s in result["first_fire_steps"])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Holley Terminator X Startup Tune — {html.escape(spec['build_name'])}</title>
<style>
  body {{ font-family: Segoe UI, Arial, sans-serif; background: #0f1116; color: #e5e7eb; padding: 24px; max-width: 1180px; margin: 0 auto; }}
  h1 {{ color: #e11d2a; margin-bottom: 4px; }}
  h2 {{ color: #f8fafc; border-bottom: 1px solid #334155; padding-bottom: 4px; margin-top: 24px; }}
  h3 {{ color: #cbd5e1; margin: 12px 0 6px; }}
  .meta {{ color: #9ca3af; font-size: 14px; margin-bottom: 16px; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; margin: 14px 0; }}
  .card {{ background: #171a22; border: 1px solid #2b303d; border-radius: 8px; padding: 10px 12px; }}
  .card .lbl {{ font-size: 11px; color: #9ca3af; text-transform: uppercase; }}
  .card .val {{ font-size: 18px; font-weight: 700; color: #f8fafc; margin-top: 3px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 11px; margin-top: 8px; font-family: Consolas, monospace; }}
  th, td {{ border: 1px solid #2b303d; padding: 4px 5px; text-align: center; }}
  th {{ background: #1e3a8a; color: #ffffff; }}
  td {{ background: #14171f; }}
  .w-critical {{ color: #fca5a5; }}
  .w-warning {{ color: #fde68a; }}
  .w-info {{ color: #86efac; }}
  @media print {{ body {{ background: #fff; color: #111; }} th {{ background: #1e3a8a !important; color: #fff !important; }} td {{ background: #fff; color: #111; }} }}
</style>
</head>
<body>
  <h1>Holley Terminator X — Startup Calibration Sheet</h1>
  <div class="meta">{html.escape(spec['build_name'])} • {html.escape(summary['engine_label'])} • {spec['displacement_cid']:.0f} CID • {spec['compression_ratio']:.1f}:1 CR • {html.escape(summary['fuel_label'])}</div>
  <div class="cards">
    <div class="card"><div class="lbl">Est. Flywheel HP</div><div class="val">~{summary['est_flywheel_hp']} HP</div></div>
    <div class="card"><div class="lbl">Est. Peak IDC</div><div class="val">{summary['est_peak_idc_pct']:.1f}%</div></div>
    <div class="card"><div class="lbl">Effective Injector</div><div class="val">{summary['effective_injector_lb_hr']:.1f} lb/hr</div></div>
    <div class="card"><div class="lbl">Hot Idle Target</div><div class="val">{summary['hot_idle_rpm']} RPM</div></div>
    <div class="card"><div class="lbl">NA WOT / Peak Boost Spark</div><div class="val">{summary['na_wot_spark_deg']:.1f}° / {summary['peak_boost_spark_deg']:.1f}°</div></div>
  </div>
  <h2>Preflight Engineering & Safety Audit</h2>
  <ul>{warn_html}</ul>
  <h2>First-Fire Startup Sequence</h2>
  <ol>{steps_html}</ol>
  <h2>Terminator X V3 Wizard & ICF Setup Checklist</h2>
  {checklist_html}
  <h2>Cold-Start & Idle Schedule</h2>
  <table><thead><tr><th>Coolant Temp</th><th>Target Idle</th><th>Cranking Fuel</th><th>Afterstart Enrich</th><th>IAC Park</th></tr></thead><tbody>{warmup_rows}</tbody></table>
  {_render_table("16×16 Base Fuel VE Table (Conservative Safe-Rich)", "ve")}
  {_render_table("16×16 Base Spark Timing Table (Conservative First-Fire)", "spark", "°")}
  {_render_table("16×16 Target AFR Table (Gasoline Scale)", "afr")}
</body>
</html>"""
