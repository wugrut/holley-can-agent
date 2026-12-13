"""
holley_can.tuning — Modular EFI tuning, vehicle physics, post-pull analysis, and file watcher package.
"""

from .post_pull import (
    PostPullDetector,
    build_safety_alerts,
    compare_scorecards,
    worst_alert_level,
)
from .startup_builder import (
    STARTER_PRESETS,
    StartupBuildSpec,
    generate_startup_tune,
    render_startup_guide_html,
    resample_2d_table,
)
from .ve_optimizer import VECellAccumulator, VETableOptimizer
from .vehicle_physics import (
    FAIRMONT_PLATFORM_SPEC,
    MAP_AXIS,
    RPM_AXIS,
    compute_4l80e_converter_metrics,
    compute_manifold_referenced_fuel_metrics,
    estimate_wideband_transport_delay_s,
    is_sloppy_transbrake_staging,
    normalize_vehicle_spec,
)
from .watcher import AutoHandoffWatcher

__all__ = [
    "FAIRMONT_PLATFORM_SPEC",
    "MAP_AXIS",
    "RPM_AXIS",
    "normalize_vehicle_spec",
    "compute_manifold_referenced_fuel_metrics",
    "estimate_wideband_transport_delay_s",
    "is_sloppy_transbrake_staging",
    "compute_4l80e_converter_metrics",
    "VECellAccumulator",
    "VETableOptimizer",
    "build_safety_alerts",
    "worst_alert_level",
    "compare_scorecards",
    "PostPullDetector",
    "AutoHandoffWatcher",
    "STARTER_PRESETS",
    "StartupBuildSpec",
    "generate_startup_tune",
    "render_startup_guide_html",
    "resample_2d_table",
]
