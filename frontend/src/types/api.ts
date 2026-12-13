export interface CircuitFault {
  healthy: boolean;
  code?: number;
  label?: string;
  severity?: string;
}

export interface LiveChannel {
  name: string;
  label: string;
  unit: string;
  value: number;
  value_b?: number;
  circuit_fault?: CircuitFault;
  timestamp: number;
  age_ms?: number;
}

export interface ChannelCatalogEntry {
  index: number;
  name: string;
  label: string;
  unit: string;
  category: string;
  min_val: number | null;
  max_val: number | null;
  value_b_name: string | null;
  value_b_label: string | null;
}

export interface ChannelsCatalogResponse {
  total: number;
  channels: ChannelCatalogEntry[];
}

export interface CopilotStatusResponse {
  gemini_active: boolean;
  model: string;
  genai_installed: boolean;
  has_api_key: boolean;
  history_turns: number;
  vehicle: string | null;
}

export interface CopilotAskResponse {
  answer?: string;
  error?: string;
  engine?: string;
  model?: string;
  tools_used?: string[];
  fallback_reason?: string | null;
}

export interface HardwareAdapterInfo {
  adapter_type: string;
  name: string;
  channel?: string;
  available?: boolean;
  recommended?: boolean;
  description?: string;
}

export interface HardwareStatusResponse {
  interface: string;
  channel: string;
  bitrate: number;
  is_running: boolean;
  ecu_serial: number | null;
  winusb_lock: {
    locked: boolean;
    processes: unknown[];
    hint?: string;
  };
  stats: Record<string, unknown>;
}

export interface HardwareAdaptersResponse {
  current_interface: string;
  current_channel: string;
  bitrate: number;
  is_running: boolean;
  adapters: HardwareAdapterInfo[];
}

export interface LiveAlert {
  id: string;
  alert_type: string;
  severity: "info" | "warning" | "critical";
  channel?: string;
  message: string;
  value?: number;
  threshold?: number;
  timestamp: number;
  active?: boolean;
}

export interface SafetyAlert {
  level: "info" | "warning" | "critical";
  category?: string;
  message: string;
}

export interface VirtualDynoPoint {
  rpm: number;
  whp: number;
  wtq: number;
}

export interface VirtualDynoCurve {
  available: boolean;
  weight_lbs: number;
  peak_whp: number;
  peak_whp_rpm: number;
  peak_wtq: number;
  peak_wtq_rpm: number;
  points: VirtualDynoPoint[];
}

export interface PullScorecard {
  verdict?: string;
  summary?: string;
  peak_boost_psig?: number;
  peak_rpm?: number;
  avg_afr?: number;
  target_afr?: number;
  afr_error?: number;
  min_fuel_pressure_psi?: number;
  min_differential_fuel_psi?: number;
  max_injector_duty_pct?: number;
  max_knock_retard_deg?: number;
  safety_level?: "info" | "warning" | "critical";
  safety_alerts?: SafetyAlert[];
  virtual_dyno?: VirtualDynoCurve | null;
  trace?: Array<{
    t?: number;
    rpm?: number;
    boost?: number;
    boost_psig?: number;
    afr?: number;
    target_afr?: number;
    diff_fp?: number;
    knock?: number;
  }>;
}

export interface PullComparison {
  previous_log?: string | null;
  current_log?: string | null;
  peak_boost_psig?: number | null;
  peak_rpm?: number | null;
  afr_error?: number | null;
  min_differential_fuel_psi?: number | null;
  max_knock_retard_deg?: number | null;
  max_injector_duty_pct?: number | null;
  afr_error_improved?: boolean | null;
}

export interface VeCell {
  rpm: number;
  map_kpa: number;
  hits: number;
  base_ve: number;
  recommended_ve: number;
  correction_pct: number;
  raw_correction_pct: number;
  confidence: "none" | "low" | "medium" | "high" | "projected" | string;
  limited: boolean;
  projected?: boolean;
  projected_from_map_kpa?: number | null;
  cl_comp_pct: number;
  learn_pct: number;
  afr_avg: number | null;
  target_afr: number | null;
  fp_warning: boolean;
  fuel_psi?: number | null;
  diff_fuel_psi?: number | null;
  knock_deg: number;
  spark_deg?: number | null;
  suggested_spark_pull_deg?: number;
  manual_override?: boolean;
}

export interface VeMatrixRow {
  map_kpa: number;
  boost_psig: number;
  cells: VeCell[];
}

export interface TuneRevision {
  id: string;
  timestamp?: number;
  label?: string;
  source?: string;
  cells_touched?: number;
}

export interface VeMatrixPayload {
  platform: string;
  engine: string;
  fuel_unit: "afr" | "lambda";
  source: string | null;
  last_source: string | null;
  max_step_pct: number;
  min_hits: number;
  low_confidence_cells: number;
  limited_cells: number;
  projected_cells?: number;
  boost_safety_extrapolate?: boolean;
  cells_populated: number;
  cells_touched: number;
  cells_needing_change: number;
  total_samples: number;
  filtered_samples: number;
  include_learn: boolean;
  learn_action_notice: string;
  rpm_axis: number[];
  map_axis_desc: number[];
  loaded_terx_path: string | null;
  loaded_terx_comment: string | null;
  last_datalog_embedded_tune?: string | null;
  tune_mismatch_warning?: string | null;
  knock_cells?: number;
  base_fuel_psi?: number;
  rows: VeMatrixRow[];
  holley_tsv_ve: string;
  holley_tsv_correction_pct: string;
  holley_tsv_spark?: string | null;
  scorecards?: PullScorecard[];
  latest_scorecard?: PullScorecard | null;
  pull_comparison?: PullComparison | null;
  safety_alerts?: SafetyAlert[];
  safety_level?: "info" | "warning" | "critical";
  has_spark_table?: boolean;
  handoff_mode?: string;
  last_auto_ingested_log?: string | null;
  tune_history?: TuneRevision[];
}

export interface TerxCalibrationSummary {
  path: string;
  filename: string;
  folder?: string;
  filesize_bytes: number;
  mtime: number;
  checksum_verified: boolean;
  crc?: string;
  tune_comment?: string;
  wizard_version?: string;
  error?: string;
}

export interface PyWebviewBrowseResult {
  status: "selected" | "cancelled" | "error";
  path?: string;
  message?: string;
}

declare global {
  interface Window {
    pywebview?: {
      api?: {
        browse_terx?: () => Promise<PyWebviewBrowseResult>;
      };
    };
  }
}

export interface TerxDiscoverResponse {
  status: string;
  count: number;
  calibrations: TerxCalibrationSummary[];
  active_tune: string | null;
}

export type GaugeStyle = "dial" | "bar" | "stat" | "chart";
export type GaugeSize = "normal" | "wide" | "large";

export interface GaugeConfig {
  id: string;
  channel: string;
  label: string;
  unit: string;
  type: GaugeStyle;
  size: GaugeSize;
  min: number;
  max: number;
  warn?: number | null;
  danger?: number | null;
  target?: number | null;
}

export type PresetKey = "drag" | "street" | "dyno" | "diagnostics" | "custom";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  author: string;
  time: string;
  content: string;
  engine?: string;
}

export interface WsAutoPullEvent {
  type: "auto_pull_analyzed";
  log_name: string;
  scorecard?: PullScorecard | null;
  safety_alerts?: SafetyAlert[];
  safety_level?: "info" | "warning" | "critical";
  gemini_answer?: string | null;
  matrix?: VeMatrixPayload;
  timestamp: number;
}

export interface WsAutoTuneEvent {
  type: "auto_tune_detected";
  tune_name: string;
  path?: string;
  gemini_answer?: string | null;
  timestamp: number;
}

export interface StartupBuildSpec {
  build_name: string;
  engine_family: string;
  cylinders: number;
  displacement_cid: number;
  compression_ratio: number;
  head_material: "aluminum" | "iron";
  cam_profile: "stock" | "mild_street" | "stage2_choppy" | "aggressive_race";
  redline_rpm: number;
  aspiration: "na" | "turbo" | "supercharger_centri" | "supercharger_pd";
  target_boost_psi: number;
  intercooler: "none" | "air_to_air" | "air_to_water";
  map_sensor_bar: number;
  fuel_type: "pump_87" | "pump_91" | "pump_93" | "e85" | "race_110";
  injector_lb_hr: number;
  injector_rated_psi: number;
  base_fuel_psi: number;
  boost_referenced_fpr: boolean;
  ignition_trigger: "ls_24x" | "ls_58x" | "crank_hall" | "mag_distributor" | "tfi_hei";
  transmission: "manual" | "non_ecu_auto" | "4l60e" | "4l80e";
  converter_stall_rpm: number;
  rear_gear: number;
  tire_diameter_in: number;
}

export interface StartupPreset {
  id: string;
  name: string;
  description: string;
  spec: StartupBuildSpec;
}

export interface StartupTuneWarning {
  level: "info" | "warning" | "critical";
  title: string;
  detail: string;
}

export interface StartupTuneRow {
  map_kpa: number;
  boost_psig: number;
  ve: number[];
  spark: number[];
  afr: number[];
}

export interface StartupWarmupRow {
  ect_f: number;
  target_idle_rpm: number;
  cranking_fuel_pct: number;
  afterstart_enrich_pct: number;
  iac_park_pct: number;
}

export interface StartupTuneResponse {
  status: string;
  spec: StartupBuildSpec;
  summary: {
    engine_label: string;
    cam_label: string;
    fuel_label: string;
    est_flywheel_hp: number;
    effective_injector_lb_hr: number;
    required_fuel_lb_hr: number;
    est_peak_idc_pct: number;
    max_needed_kpa: number;
    recommended_map_bar: number;
    hot_idle_rpm: number;
    idle_spark_deg: number;
    na_wot_spark_deg: number;
    peak_boost_spark_deg: number;
    safe_rich_margin_pct: number;
  };
  warnings: StartupTuneWarning[];
  rpm_axis: number[];
  map_axis_asc: number[];
  map_axis_desc: number[];
  ve_table_asc: number[][];
  spark_table_asc: number[][];
  afr_table_asc: number[][];
  rows_desc: StartupTuneRow[];
  tsv: {
    ve: string;
    spark: string;
    afr: string;
    rpm_axis: string;
    map_axis_desc: string;
  };
  warmup_schedule: StartupWarmupRow[];
  transmission_baseline: {
    type: string;
    wot_1_2: string;
    wot_2_3: string;
    wot_3_4: string;
    tcc_lockup: string;
    guidance: string;
  };
  wizard_checklist: Array<{
    section: string;
    items: string[];
  }>;
  first_fire_steps: string[];
}

export interface VehicleProfileLimits {
  base_fuel_psi: number;
  standard_boost_min_psi: number;
  standard_boost_max_psi: number;
  pump_blend_boost_cut_psi: number;
  max_e85_boost_psi: number;
  max_rpm: number;
  min_coolant_f: number;
}

export interface VehicleProfileData {
  vehicle: string;
  engine: string;
  camshaft: string;
  turbo: string;
  ignition: string;
  fuel_system: string;
  transmission: string;
  rear_axle: string;
  final_drive_ratio: number;
  tire_diameter_in: number;
  limits: VehicleProfileLimits;
}

export interface DiscoveredDatalogEntry {
  name: string;
  path: string;
  size_bytes?: number;
  modified?: number;
}

export interface ReplayFrame {
  t: number;
  channels: Record<string, number>;
}

export interface ReplayDataPayload {
  status: string;
  filename: string;
  path: string;
  total_rows: number;
  duration_s: number;
  frames: ReplayFrame[];
  message?: string;
}

export interface RunLogSession {
  id: number;
  name: string;
  start_time: number;
  end_time?: number | null;
}
