import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../services/api";
import type {
  StartupBuildSpec,
  StartupPreset,
  StartupTuneResponse,
  VeMatrixPayload,
} from "../types/api";

interface StartupTunePanelProps {
  activeTerxPath: string | null;
  onAppliedToStudio: (matrix: VeMatrixPayload, label: string) => void;
  onAskGemini: (prompt: string) => void;
  onOpenTunePicker: () => void;
}

const DEFAULT_SPEC: StartupBuildSpec = {
  build_name: "New Terminator X Build",
  engine_family: "ls_gen3_4",
  cylinders: 8,
  displacement_cid: 325,
  compression_ratio: 9.5,
  head_material: "aluminum",
  cam_profile: "mild_street",
  redline_rpm: 6500,
  aspiration: "na",
  target_boost_psi: 0,
  intercooler: "none",
  map_sensor_bar: 1,
  fuel_type: "pump_93",
  injector_lb_hr: 42,
  injector_rated_psi: 43.5,
  base_fuel_psi: 58,
  boost_referenced_fpr: false,
  ignition_trigger: "ls_24x",
  transmission: "4l80e",
  converter_stall_rpm: 2800,
  rear_gear: 3.55,
  tire_diameter_in: 27,
};

function terminatorXRainbowColor(norm: number, reverse = false): string {
  const t = Math.max(0, Math.min(1, reverse ? 1 - norm : norm));
  const hue = t * 280;
  return `hsl(${hue.toFixed(0)}, 92%, 52%)`;
}

type OutputTab = "ve" | "spark" | "afr" | "warmup" | "checklist";

export function StartupTunePanel({
  activeTerxPath,
  onAppliedToStudio,
  onAskGemini,
  onOpenTunePicker,
}: StartupTunePanelProps) {
  const [presets, setPresets] = useState<StartupPreset[]>([]);
  const [spec, setSpec] = useState<StartupBuildSpec>(DEFAULT_SPEC);
  const [result, setResult] = useState<StartupTuneResponse | null>(null);
  const [dirty, setDirty] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [outputTab, setOutputTab] = useState<OutputTab>("ve");
  const [patchSpark, setPatchSpark] = useState(true);
  const [updateAxes, setUpdateAxes] = useState(false);
  const [actionBusy, setActionBusy] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);

  const runGenerate = useCallback(async (targetSpec: StartupBuildSpec) => {
    setGenerating(true);
    setStatusMsg(null);
    try {
      const res = await api.generateStartupTune(targetSpec);
      setResult(res);
      setDirty(false);
    } catch (err) {
      setStatusMsg({ kind: "err", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setGenerating(false);
    }
  }, []);

  useEffect(() => {
    api
      .getStartupPresets()
      .then((res) => setPresets(res.presets || []))
      .catch(() => {});
    runGenerate(DEFAULT_SPEC);
  }, [runGenerate]);

  const updateField = <K extends keyof StartupBuildSpec>(key: K, value: StartupBuildSpec[K]) => {
    setSpec((prev) => {
      const next = { ...prev, [key]: value };
      if (key === "aspiration") {
        if (value === "na") {
          next.target_boost_psi = 0;
          next.intercooler = "none";
          next.map_sensor_bar = 1;
        } else {
          if (prev.target_boost_psi <= 0) next.target_boost_psi = 10;
          if (prev.map_sensor_bar < 2) next.map_sensor_bar = next.target_boost_psi > 12 ? 3 : 2;
          if (prev.intercooler === "none") next.intercooler = "air_to_air";
          next.boost_referenced_fpr = true;
        }
      }
      if (key === "engine_family") {
        if (value === "ls_gen3_4") next.ignition_trigger = "ls_24x";
        else if (value === "lt_gen5" || value === "hemi_gen3") next.ignition_trigger = "ls_58x";
        else if (value === "sbf_windsor") next.ignition_trigger = "tfi_hei";
        else if (value === "sbc" || value === "bbc") next.ignition_trigger = "mag_distributor";
      }
      return next;
    });
    setDirty(true);
  };

  const applyPreset = (preset: StartupPreset) => {
    setSpec(preset.spec);
    runGenerate(preset.spec);
  };

  const tableRange = useMemo(() => {
    if (!result || (outputTab !== "ve" && outputTab !== "spark" && outputTab !== "afr")) {
      return { min: 0, max: 100 };
    }
    const vals: number[] = [];
    for (const row of result.rows_desc) {
      for (const v of row[outputTab]) {
        if (typeof v === "number" && Number.isFinite(v)) vals.push(v);
      }
    }
    if (!vals.length) return { min: 0, max: 100 };
    const min = Math.min(...vals);
    const max = Math.max(...vals);
    return { min, max: max > min ? max : min + 1 };
  }, [result, outputTab]);

  const copyTsv = async (text: string, label: string) => {
    await navigator.clipboard.writeText(text);
    setStatusMsg({ kind: "ok", text: `Copied ${label} to clipboard (ready for Ctrl+V in Terminator X).` });
  };

  const handleLoadIntoStudio = async () => {
    setActionBusy("studio");
    setStatusMsg(null);
    try {
      const res = await api.applyStartupToStudio(spec);
      setResult(res.startup);
      setDirty(false);
      onAppliedToStudio(res.matrix, res.startup.spec.build_name);
    } catch (err) {
      setStatusMsg({ kind: "err", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setActionBusy(null);
    }
  };

  const handlePatchTerx = async () => {
    setActionBusy("terx");
    setStatusMsg(null);
    try {
      const res = await api.patchStartupIntoTerx(spec, {
        source_path: activeTerxPath,
        update_fuel_axes: updateAxes,
        patch_spark: patchSpark,
      });
      if (res.status !== "success") {
        setStatusMsg({ kind: "err", text: res.message || "Failed to patch .terx file." });
        return;
      }
      setStatusMsg({
        kind: "ok",
        text: `${res.message} (${res.output_path}) — CRC ${res.crc}`,
      });
      if (res.matrix) {
        onAppliedToStudio(res.matrix, res.output_filename || spec.build_name);
      }
    } catch (err) {
      setStatusMsg({ kind: "err", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setActionBusy(null);
    }
  };

  const handleDownloadGuide = async () => {
    setActionBusy("guide");
    setStatusMsg(null);
    try {
      const { blob, filename } = await api.downloadStartupGuideHtml(spec);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setStatusMsg({ kind: "ok", text: `Downloaded printable Startup Guide (${filename}).` });
    } catch (err) {
      setStatusMsg({ kind: "err", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setActionBusy(null);
    }
  };

  const handleAskGeminiReview = () => {
    if (!result) return;
    const s = result.spec;
    const sum = result.summary;
    const warnLines = result.warnings.map((w) => `[${w.level.toUpperCase()}] ${w.title}`).join("; ");
    const prompt =
      `Review this brand-new Holley Terminator X startup base tune for "${s.build_name}": ` +
      `${sum.engine_label}, ${s.cylinders} cyl, ${s.displacement_cid} CID, ${s.compression_ratio}:1 CR (${s.head_material} heads), ` +
      `cam=${s.cam_profile}, redline=${s.redline_rpm} RPM, aspiration=${s.aspiration} (target boost=${s.target_boost_psi} PSI, ` +
      `intercooler=${s.intercooler}, ${s.map_sensor_bar}-bar MAP), fuel=${sum.fuel_label}, ` +
      `injectors=${s.injector_lb_hr} lb/hr @ ${s.injector_rated_psi} PSI running at ${s.base_fuel_psi} PSI base ` +
      `(${s.boost_referenced_fpr ? "1:1 boost-ref" : "non-boost-ref"}, eff=${sum.effective_injector_lb_hr} lb/hr, est peak IDC=${sum.est_peak_idc_pct}% @ ~${sum.est_flywheel_hp} FWHP), ` +
      `trigger=${s.ignition_trigger}, trans=${s.transmission} (stall=${s.converter_stall_rpm} RPM). ` +
      `Generated startup targets: Hot idle ${sum.hot_idle_rpm} RPM @ ${sum.idle_spark_deg}° timing, NA WOT ${sum.na_wot_spark_deg}°, Peak boost ${sum.peak_boost_spark_deg}°. ` +
      `Preflight notes: ${warnLines}. ` +
      `Audit this startup baseline for first-fire safety, highlight any gotchas for this exact combination, and list what to watch on first start & initial street tuning.`;
    onAskGemini(prompt);
  };

  const isBoosted = spec.aspiration !== "na";
  const isAuto = spec.transmission !== "manual";
  const activeBaseName = activeTerxPath ? activeTerxPath.split(/[\\/]/).pop() : null;

  return (
    <main className="startup-workspace">
      {/* Left Column: Build Specification Form */}
      <section className="panel startup-form-panel">
        <div className="panel-header">
          <div className="panel-title-group">
            <span className="panel-icon">🛠️</span>
            <h2>NEW BUILD STARTUP TUNE GENERATOR</h2>
          </div>
          {dirty && <span className="startup-dirty-pill">Unsaved Spec Edits</span>}
        </div>

        <div className="startup-form-scroll">
          {/* Starter Presets */}
          {presets.length > 0 && (
            <div className="startup-section">
              <div className="startup-section-title">QUICK STARTER BUILDS</div>
              <div className="startup-preset-chips">
                {presets.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    className="startup-preset-chip"
                    onClick={() => applyPreset(p)}
                    title={p.description}
                  >
                    ⚡ {p.name}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Engine Architecture */}
          <div className="startup-section">
            <div className="startup-section-title">1. ENGINE ARCHITECTURE</div>
            <div className="startup-grid-2">
              <label className="startup-field startup-span-2">
                <span>Build Name</span>
                <input
                  type="text"
                  value={spec.build_name}
                  onChange={(e) => updateField("build_name", e.target.value)}
                  placeholder="e.g. 5.3L Turbo LS Swap"
                />
              </label>

              <label className="startup-field startup-span-2">
                <span>Engine Family</span>
                <select
                  value={spec.engine_family}
                  onChange={(e) => updateField("engine_family", e.target.value)}
                >
                  <option value="ls_gen3_4">GM LS Gen III / IV (4.8 / 5.3 / 5.7 / 6.0 / 6.2)</option>
                  <option value="lt_gen5">GM LT / Gen V (Port Injection)</option>
                  <option value="sbf_windsor">Ford Small Block Windsor (302 / 347 / 351W)</option>
                  <option value="sbc">GM Small Block Chevy (350 / 383 / 400)</option>
                  <option value="bbc">GM Big Block Chevy (454 / 496 / 540+)</option>
                  <option value="coyote">Ford Coyote 5.0L DOHC</option>
                  <option value="hemi_gen3">Mopar Gen III Hemi (5.7 / 6.1 / 6.4)</option>
                  <option value="custom">Custom / Universal EFI Engine</option>
                </select>
              </label>

              <label className="startup-field">
                <span>Displacement (CID)</span>
                <input
                  type="number"
                  min={60}
                  max={750}
                  step={1}
                  value={spec.displacement_cid}
                  onChange={(e) => updateField("displacement_cid", Number(e.target.value) || 325)}
                />
              </label>

              <label className="startup-field">
                <span>Cylinders</span>
                <select
                  value={spec.cylinders}
                  onChange={(e) => updateField("cylinders", Number(e.target.value))}
                >
                  <option value={8}>8 Cylinder (V8)</option>
                  <option value={6}>6 Cylinder (V6 / I6)</option>
                  <option value={4}>4 Cylinder (I4)</option>
                </select>
              </label>

              <label className="startup-field">
                <span>Compression Ratio (:1)</span>
                <input
                  type="number"
                  min={7.0}
                  max={14.5}
                  step={0.1}
                  value={spec.compression_ratio}
                  onChange={(e) => updateField("compression_ratio", Number(e.target.value) || 9.5)}
                />
              </label>

              <label className="startup-field">
                <span>Cylinder Heads</span>
                <select
                  value={spec.head_material}
                  onChange={(e) => updateField("head_material", e.target.value as "aluminum" | "iron")}
                >
                  <option value="aluminum">Aluminum Heads</option>
                  <option value="iron">Cast Iron Heads</option>
                </select>
              </label>

              <label className="startup-field">
                <span>Camshaft Profile</span>
                <select
                  value={spec.cam_profile}
                  onChange={(e) =>
                    updateField("cam_profile", e.target.value as StartupBuildSpec["cam_profile"])
                  }
                >
                  <option value="stock">Stock / Tow (Smooth Idle)</option>
                  <option value="mild_street">Mild Street (Light Lope)</option>
                  <option value="stage2_choppy">Stage 2 / Choppy Street-Strip</option>
                  <option value="aggressive_race">Aggressive Race / High Overlap</option>
                </select>
              </label>

              <label className="startup-field">
                <span>Redline / Shift Ceiling (RPM)</span>
                <input
                  type="number"
                  min={4800}
                  max={8800}
                  step={100}
                  value={spec.redline_rpm}
                  onChange={(e) => updateField("redline_rpm", Number(e.target.value) || 6500)}
                />
              </label>
            </div>
          </div>

          {/* Induction & MAP */}
          <div className="startup-section">
            <div className="startup-section-title">2. INDUCTION &amp; MAP SENSOR</div>
            <div className="startup-grid-2">
              <label className="startup-field">
                <span>Aspiration</span>
                <select
                  value={spec.aspiration}
                  onChange={(e) =>
                    updateField("aspiration", e.target.value as StartupBuildSpec["aspiration"])
                  }
                >
                  <option value="na">Naturally Aspirated (NA)</option>
                  <option value="turbo">Turbocharged (Single / Twin)</option>
                  <option value="supercharger_centri">Centrifugal Supercharger</option>
                  <option value="supercharger_pd">Positive-Displacement Blower</option>
                </select>
              </label>

              <label className="startup-field">
                <span>Target Peak Boost (PSI)</span>
                <input
                  type="number"
                  min={0}
                  max={40}
                  step={1}
                  disabled={!isBoosted}
                  value={isBoosted ? spec.target_boost_psi : 0}
                  onChange={(e) => updateField("target_boost_psi", Number(e.target.value) || 0)}
                />
              </label>

              <label className="startup-field">
                <span>MAP Sensor Rating</span>
                <select
                  value={spec.map_sensor_bar}
                  onChange={(e) => updateField("map_sensor_bar", Number(e.target.value))}
                >
                  <option value={1}>1-Bar MAP (NA — up to 105 kPa)</option>
                  <option value={2}>2-Bar MAP (up to ~14 PSI)</option>
                  <option value={3}>3-Bar MAP (up to ~28 PSI)</option>
                  <option value={4}>4-Bar MAP (up to ~43 PSI)</option>
                  <option value={5}>5-Bar MAP (up to ~58 PSI)</option>
                </select>
              </label>

              <label className="startup-field">
                <span>Intercooler</span>
                <select
                  disabled={!isBoosted}
                  value={isBoosted ? spec.intercooler : "none"}
                  onChange={(e) =>
                    updateField("intercooler", e.target.value as StartupBuildSpec["intercooler"])
                  }
                >
                  <option value="none">None</option>
                  <option value="air_to_air">Air-to-Air Intercooler</option>
                  <option value="air_to_water">Air-to-Water Intercooler</option>
                </select>
              </label>
            </div>
          </div>

          {/* Fuel System */}
          <div className="startup-section">
            <div className="startup-section-title">3. FUEL &amp; INJECTORS</div>
            <div className="startup-grid-2">
              <label className="startup-field startup-span-2">
                <span>Fuel Type</span>
                <select
                  value={spec.fuel_type}
                  onChange={(e) =>
                    updateField("fuel_type", e.target.value as StartupBuildSpec["fuel_type"])
                  }
                >
                  <option value="pump_93">93 Octane Premium Pump Gas</option>
                  <option value="pump_91">91 Octane Premium Pump Gas</option>
                  <option value="e85">E85 / Flex Ethanol (Gas-Scale AFR)</option>
                  <option value="race_110">110+ Octane Race Fuel (C16 / Q16)</option>
                  <option value="pump_87">87 Octane Regular Unleaded</option>
                </select>
              </label>

              <label className="startup-field">
                <span>Injector Size (lb/hr)</span>
                <input
                  type="number"
                  min={14}
                  max={260}
                  step={1}
                  value={spec.injector_lb_hr}
                  onChange={(e) => updateField("injector_lb_hr", Number(e.target.value) || 42)}
                />
              </label>

              <label className="startup-field">
                <span>Rated Flow Pressure (PSI)</span>
                <select
                  value={spec.injector_rated_psi}
                  onChange={(e) => updateField("injector_rated_psi", Number(e.target.value))}
                >
                  <option value={43.5}>43.5 PSI (3-Bar Standard)</option>
                  <option value={58}>58.0 PSI (4-Bar GM LS)</option>
                </select>
              </label>

              <label className="startup-field">
                <span>Base Fuel Rail Pressure (PSI)</span>
                <input
                  type="number"
                  min={30}
                  max={85}
                  step={0.5}
                  value={spec.base_fuel_psi}
                  onChange={(e) => updateField("base_fuel_psi", Number(e.target.value) || 58)}
                />
              </label>

              <label className="startup-checkbox-field">
                <input
                  type="checkbox"
                  checked={spec.boost_referenced_fpr}
                  onChange={(e) => updateField("boost_referenced_fpr", e.target.checked)}
                />
                <span>1:1 Boost/Vac Referenced FPR</span>
              </label>
            </div>
          </div>

          {/* Ignition & Drivetrain */}
          <div className="startup-section">
            <div className="startup-section-title">4. IGNITION &amp; DRIVETRAIN</div>
            <div className="startup-grid-2">
              <label className="startup-field">
                <span>Ignition / Crank Trigger</span>
                <select
                  value={spec.ignition_trigger}
                  onChange={(e) =>
                    updateField("ignition_trigger", e.target.value as StartupBuildSpec["ignition_trigger"])
                  }
                >
                  <option value="ls_24x">GM LS 24x (Black Crank Sensor)</option>
                  <option value="ls_58x">GM LS / LT 58x (Gray Crank Sensor)</option>
                  <option value="crank_hall">Holley Dual-Sync / Hall Crank Trigger</option>
                  <option value="mag_distributor">Magnetic Distributor / Hyperspark</option>
                  <option value="tfi_hei">Ford TFI / GM HEI</option>
                </select>
              </label>

              <label className="startup-field">
                <span>Transmission</span>
                <select
                  value={spec.transmission}
                  onChange={(e) =>
                    updateField("transmission", e.target.value as StartupBuildSpec["transmission"])
                  }
                >
                  <option value="manual">Manual Transmission</option>
                  <option value="non_ecu_auto">TH350 / TH400 / Powerglide</option>
                  <option value="4l60e">GM 4L60E (Terminator X MAX)</option>
                  <option value="4l80e">GM 4L80E (Terminator X MAX)</option>
                </select>
              </label>

              {isAuto && (
                <label className="startup-field">
                  <span>Converter Stall (RPM)</span>
                  <input
                    type="number"
                    min={1600}
                    max={5800}
                    step={100}
                    value={spec.converter_stall_rpm}
                    onChange={(e) => updateField("converter_stall_rpm", Number(e.target.value) || 2800)}
                  />
                </label>
              )}

              {(spec.transmission === "4l60e" || spec.transmission === "4l80e") && (
                <>
                  <label className="startup-field">
                    <span>Rear Axle Ratio</span>
                    <input
                      type="number"
                      min={2.4}
                      max={5.5}
                      step={0.01}
                      value={spec.rear_gear}
                      onChange={(e) => updateField("rear_gear", Number(e.target.value) || 3.55)}
                    />
                  </label>
                  <label className="startup-field">
                    <span>Rear Tire Height (in)</span>
                    <input
                      type="number"
                      min={22}
                      max={36}
                      step={0.5}
                      value={spec.tire_diameter_in}
                      onChange={(e) => updateField("tire_diameter_in", Number(e.target.value) || 27)}
                    />
                  </label>
                </>
              )}
            </div>
          </div>
        </div>

        <div className="startup-form-footer">
          <button
            type="button"
            className="header-btn cta-btn startup-generate-btn"
            disabled={generating}
            onClick={() => runGenerate(spec)}
          >
            {generating ? "⏳ Calculating Safe-Start Maps..." : "⚡ Generate Startup Base Tune"}
          </button>
        </div>
      </section>

      {/* Right Column: Generated Startup Tune Preview, Warnings, Tables & Actions */}
      <section className="panel startup-output-panel">
        <div className="panel-header">
          <div className="panel-title-group">
            <div className="table-mode-pills">
              <button
                type="button"
                className={`header-btn secondary-btn ${outputTab === "ve" ? "active-pill" : ""}`}
                onClick={() => setOutputTab("ve")}
              >
                ⛽ Base VE
              </button>
              <button
                type="button"
                className={`header-btn secondary-btn ${outputTab === "spark" ? "active-pill" : ""}`}
                onClick={() => setOutputTab("spark")}
              >
                ⚡ Base Spark
              </button>
              <button
                type="button"
                className={`header-btn secondary-btn ${outputTab === "afr" ? "active-pill" : ""}`}
                onClick={() => setOutputTab("afr")}
              >
                🎯 Target AFR
              </button>
              <button
                type="button"
                className={`header-btn secondary-btn ${outputTab === "warmup" ? "active-pill" : ""}`}
                onClick={() => setOutputTab("warmup")}
              >
                🌡️ Cold Start &amp; Trans
              </button>
              <button
                type="button"
                className={`header-btn secondary-btn ${outputTab === "checklist" ? "active-pill" : ""}`}
                onClick={() => setOutputTab("checklist")}
              >
                📋 Wizard Checklist
              </button>
            </div>
          </div>
          <div className="panel-controls">
            <button
              type="button"
              className="header-btn secondary-btn"
              onClick={onOpenTunePicker}
              title="Pick an existing Terminator X Wizard .terx file to patch these startup maps into"
            >
              <span>📁</span>{" "}
              <span>{activeBaseName ? `Base: ${activeBaseName}` : "Pick Base .terx"}</span>
            </button>
          </div>
        </div>

        {result && (
          <div className="startup-output-scroll">
            {/* Engineering Summary Strip */}
            <div className="optimizer-metrics-bar startup-summary-bar">
              <div className="metric-item">
                <span className="metric-label">EST. FLYWHEEL HP</span>
                <span className="metric-val">~{result.summary.est_flywheel_hp} HP</span>
              </div>
              <div className="metric-item">
                <span className="metric-label">EST. PEAK IDC</span>
                <span
                  className={`metric-val ${
                    result.summary.est_peak_idc_pct >= 90
                      ? "idc-crit"
                      : result.summary.est_peak_idc_pct >= 80
                      ? "orange"
                      : "green"
                  }`}
                >
                  {result.summary.est_peak_idc_pct.toFixed(1)}%
                </span>
              </div>
              <div className="metric-item">
                <span className="metric-label">EFF. INJECTOR</span>
                <span className="metric-val">{result.summary.effective_injector_lb_hr} lb/hr</span>
              </div>
              <div className="metric-item">
                <span className="metric-label">HOT IDLE / SPARK</span>
                <span className="metric-val">
                  {result.summary.hot_idle_rpm} RPM • {result.summary.idle_spark_deg}°
                </span>
              </div>
              <div className="metric-item">
                <span className="metric-label">WOT / PEAK BOOST</span>
                <span className="metric-val">
                  {result.summary.na_wot_spark_deg}° / {result.summary.peak_boost_spark_deg}°
                </span>
              </div>
              <div className="metric-item">
                <span className="metric-label">FIRST-FIRE BUFFER</span>
                <span className="metric-val green">+{result.summary.safe_rich_margin_pct}% Rich</span>
              </div>
            </div>

            {/* Preflight Engineering & Safety Alerts */}
            <div className="startup-warnings">
              {result.warnings.map((w, idx) => (
                <div key={idx} className={`startup-warning-card level-${w.level}`}>
                  <strong>
                    {w.level === "critical" ? "🛑" : w.level === "warning" ? "⚠️" : "✅"} {w.title}
                  </strong>
                  <span>{w.detail}</span>
                </div>
              ))}
            </div>

            {/* 16x16 Rainbow Table Views (Base VE / Base Spark / Target AFR) */}
            {(outputTab === "ve" || outputTab === "spark" || outputTab === "afr") && (
              <div className="ve-table-wrapper startup-table-wrap">
                <table className="ve-table">
                  <thead>
                    <tr>
                      <th>MAP \ RPM</th>
                      {result.rpm_axis.map((rpm) => (
                        <th key={rpm}>{rpm}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {result.rows_desc.map((row) => (
                      <tr key={row.map_kpa}>
                        <th>
                          {row.map_kpa}
                          {row.boost_psig > 0 ? ` (${row.boost_psig}p)` : ""}
                        </th>
                        {row[outputTab].map((val, cIdx) => {
                          const norm = (val - tableRange.min) / (tableRange.max - tableRange.min);
                          // VE: Violet(low) -> Red(high); Spark & AFR: Red(low/rich/retarded) -> Violet(high/lean/advanced)
                          const reverse = outputTab === "ve";
                          const bg = terminatorXRainbowColor(norm, reverse);
                          return (
                            <td
                              key={`${row.map_kpa}-${result.rpm_axis[cIdx]}`}
                              className="ve-cell ve-cell-terx"
                              style={{ backgroundColor: bg, color: "#09090b" }}
                              title={`${row.map_kpa} kPa @ ${result.rpm_axis[cIdx]} RPM | VE: ${row.ve[cIdx].toFixed(1)}% | Spark: ${row.spark[cIdx].toFixed(1)}° | Target AFR: ${row.afr[cIdx].toFixed(1)}`}
                            >
                              <div className="ve-val">
                                {val.toFixed(1)}
                                {outputTab === "spark" ? "°" : ""}
                              </div>
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Cold Start, Idle & Transmission Baseline */}
            {outputTab === "warmup" && (
              <div className="startup-detail-grid">
                <div className="startup-info-card">
                  <h3>🌡️ Cold-Start, Cranking &amp; Idle Schedule</h3>
                  <table className="startup-schedule-table">
                    <thead>
                      <tr>
                        <th>Coolant Temp</th>
                        <th>Target Idle</th>
                        <th>Cranking Fuel</th>
                        <th>Afterstart Enrich</th>
                        <th>IAC Park</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.warmup_schedule.map((row) => (
                        <tr key={row.ect_f}>
                          <td>{row.ect_f}°F</td>
                          <td>{row.target_idle_rpm} RPM</td>
                          <td>{row.cranking_fuel_pct}%</td>
                          <td>+{row.afterstart_enrich_pct}%</td>
                          <td>{row.iac_park_pct}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="startup-info-card">
                  <h3>⚙️ Transmission &amp; Drivetrain Baseline</h3>
                  <div className="startup-kv-list">
                    <div>
                      <span>System</span>
                      <strong>{result.transmission_baseline.type}</strong>
                    </div>
                    <div>
                      <span>WOT 1 → 2 Shift</span>
                      <strong>{result.transmission_baseline.wot_1_2}</strong>
                    </div>
                    <div>
                      <span>WOT 2 → 3 Shift</span>
                      <strong>{result.transmission_baseline.wot_2_3}</strong>
                    </div>
                    <div>
                      <span>WOT 3 → 4 Shift</span>
                      <strong>{result.transmission_baseline.wot_3_4}</strong>
                    </div>
                    <div>
                      <span>TCC Lockup</span>
                      <strong>{result.transmission_baseline.tcc_lockup}</strong>
                    </div>
                  </div>
                  <p className="startup-trans-note">{result.transmission_baseline.guidance}</p>
                </div>
              </div>
            )}

            {/* Terminator X V3 Wizard Setup Checklist & First-Fire Sequence */}
            {outputTab === "checklist" && (
              <div className="startup-detail-grid">
                <div className="startup-info-card">
                  <h3>🔥 First-Fire Garage Sequence</h3>
                  <ol className="startup-ordered-list">
                    {result.first_fire_steps.map((step, i) => (
                      <li key={i}>{step}</li>
                    ))}
                  </ol>
                </div>
                {result.wizard_checklist.map((sec) => (
                  <div key={sec.section} className="startup-info-card">
                    <h3>{sec.section}</h3>
                    <ul className="startup-bullet-list">
                      {sec.items.map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Bottom Action Bar */}
        <div className="ve-action-bar clean-action-bar">
          {statusMsg && (
            <div className={`startup-status-msg ${statusMsg.kind}`}>
              {statusMsg.kind === "ok" ? "✅" : "⚠️"} {statusMsg.text}
            </div>
          )}
          <div className="action-buttons single-row-actions">
            <button
              type="button"
              className="header-btn cta-btn"
              disabled={!result || Boolean(actionBusy)}
              onClick={handleLoadIntoStudio}
              title="Load generated MAP/RPM axes, Base Fuel VE, and Base Spark directly into Tuning Studio"
            >
              {actionBusy === "studio" ? "⏳ Loading..." : "🎯 Load Into Tuning Studio"}
            </button>
            <button
              type="button"
              className="header-btn secondary-btn"
              disabled={!result || Boolean(actionBusy)}
              onClick={handlePatchTerx}
              title="Write generated safe-start Fuel VE & Spark tables into a new CRC-verified .terx file cloned from your base Terminator X Wizard tune"
            >
              {actionBusy === "terx" ? "⏳ Patching..." : "💾 Patch Into .terx"}
            </button>
            <button
              type="button"
              className="header-btn secondary-btn"
              disabled={!result}
              onClick={() => result && copyTsv(result.tsv.ve, "16×16 Startup Base VE")}
            >
              📋 Copy VE
            </button>
            <button
              type="button"
              className="header-btn secondary-btn"
              disabled={!result}
              onClick={() => result && copyTsv(result.tsv.spark, "16×16 Startup Base Spark")}
            >
              📋 Copy Spark
            </button>
            <button
              type="button"
              className="header-btn secondary-btn"
              disabled={!result}
              onClick={() => result && copyTsv(result.tsv.afr, "16×16 Startup Target AFR")}
            >
              📋 Copy AFR
            </button>
            <button
              type="button"
              className="header-btn secondary-btn"
              disabled={!result}
              onClick={handleAskGeminiReview}
            >
              ✨ Ask Gemini Review
            </button>
            <button
              type="button"
              className="header-btn secondary-btn"
              disabled={!result || Boolean(actionBusy)}
              onClick={handleDownloadGuide}
            >
              📄 Printable Guide
            </button>
          </div>
          <div className="startup-patch-options">
            <label className="toggle-control compact-toggle">
              <input
                type="checkbox"
                checked={patchSpark}
                onChange={(e) => setPatchSpark(e.target.checked)}
              />
              <span>Patch Base Spark into .terx</span>
            </label>
            <label
              className="toggle-control compact-toggle"
              title="Keep unchecked to resample safely onto your .terx file's existing MAP/RPM breakpoints so Target AFR & Learn axes remain 100% aligned."
            >
              <input
                type="checkbox"
                checked={updateAxes}
                onChange={(e) => setUpdateAxes(e.target.checked)}
              />
              <span>Also overwrite .terx Fuel MAP/RPM axes</span>
            </label>
            <span className="startup-disclaimer">
              🛡️ Base ICF settings (crank/cam trigger, injector deadtime, MAP sensor) stay configured in Terminator X V3 Wizard.
            </span>
          </div>
        </div>
      </section>
    </main>
  );
}
