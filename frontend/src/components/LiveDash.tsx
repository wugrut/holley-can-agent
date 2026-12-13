import { useEffect, useState, type FormEvent } from "react";
import { DASH_PRESETS, loadCustomPreset, saveCustomPreset } from "../data/presets";
import { api } from "../services/api";
import type {
  ChannelCatalogEntry,
  GaugeConfig,
  GaugeSize,
  GaugeStyle,
  LiveChannel,
  PresetKey,
  RunLogSession,
} from "../types/api";
import { GaugeTile } from "./GaugeTile";
import { PrePassChecklist } from "./PrePassChecklist";

interface LiveDashProps {
  channels: Record<string, LiveChannel>;
  historyRef: React.MutableRefObject<Record<string, number[]>>;
  catalog: ChannelCatalogEntry[];
  fps: number;
}

const PRESET_TABS: Array<{ key: PresetKey; label: string }> = [
  { key: "drag", label: "🏁 Drag Strip" },
  { key: "street", label: "🚗 Street Cruiser" },
  { key: "dyno", label: "🎯 Dyno / Tuning" },
  { key: "diagnostics", label: "🩺 Sensor Health" },
  { key: "custom", label: "⚙️ Custom" },
];

const LIVE_DASH_PRESET_KEY = "holley_live_dash_preset";

function readSavedPreset(): PresetKey {
  try {
    const raw = localStorage.getItem(LIVE_DASH_PRESET_KEY) as PresetKey | null;
    if (raw && (raw === "custom" || raw in DASH_PRESETS)) return raw;
  } catch {
    // ignore storage errors
  }
  return "drag";
}

export function LiveDash({ channels, historyRef, catalog, fps }: LiveDashProps) {
  const [preset, setPreset] = useState<PresetKey>(() => readSavedPreset());
  const [gauges, setGauges] = useState<GaugeConfig[]>(() => {
    const initial = readSavedPreset();
    return initial === "custom" ? loadCustomPreset() : DASH_PRESETS[initial];
  });
  const [peakHold, setPeakHold] = useState(false);
  const [peaks, setPeaks] = useState<Record<string, { min: number; max: number }>>({});
  const [recording, setRecording] = useState(false);
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const [sessions, setSessions] = useState<RunLogSession[]>([]);
  const [editMode, setEditMode] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editIndex, setEditIndex] = useState<number>(-1);

  const [formChannel, setFormChannel] = useState("rpm");
  const [formType, setFormType] = useState<GaugeStyle>("dial");
  const [formSize, setFormSize] = useState<GaugeSize>("normal");
  const [formLabel, setFormLabel] = useState("");
  const [formUnit, setFormUnit] = useState("");
  const [formMin, setFormMin] = useState("0");
  const [formMax, setFormMax] = useState("100");
  const [formWarn, setFormWarn] = useState("");
  const [formDanger, setFormDanger] = useState("");
  const [formTarget, setFormTarget] = useState("");

  useEffect(() => {
    api
      .getRunLogStatus()
      .then((res) => setRecording(Boolean(res.logging)))
      .catch(() => {});
  }, []);

  const toggleRecording = async () => {
    if (recording) {
      await api.stopRunLog().catch(() => {});
      setRecording(false);
      const list = await api.getRunLogSessions().catch(() => null);
      if (list) setSessions(list.sessions || []);
    } else {
      const label = `pass_${new Date().toISOString().slice(11, 19).replace(/:/g, "")}`;
      const res = await api.startRunLog(label).catch(() => null);
      if (res?.status === "success") setRecording(true);
    }
  };

  const toggleSessionsDropdown = async () => {
    const next = !sessionsOpen;
    setSessionsOpen(next);
    if (next) {
      const res = await api.getRunLogSessions().catch(() => null);
      if (res) setSessions(res.sessions || []);
    }
  };

  useEffect(() => {
    const entries = Object.entries(channels);
    if (entries.length === 0) return;
    setPeaks((prev) => {
      let changed = false;
      const next = { ...prev };
      for (const [name, ch] of entries) {
        const v = ch?.value;
        if (typeof v !== "number" || !Number.isFinite(v)) continue;
        const cur = next[name];
        if (!cur) {
          next[name] = { min: v, max: v };
          changed = true;
        } else if (v < cur.min || v > cur.max) {
          next[name] = { min: Math.min(cur.min, v), max: Math.max(cur.max, v) };
          changed = true;
        }
      }
      return changed ? next : prev;
    });
  }, [channels]);

  const selectPreset = (key: PresetKey) => {
    setPreset(key);
    setGauges(key === "custom" ? loadCustomPreset() : DASH_PRESETS[key]);
    try {
      localStorage.setItem(LIVE_DASH_PRESET_KEY, key);
    } catch {
      // ignore storage errors
    }
  };

  const openAddModal = () => {
    setEditIndex(-1);
    const first = catalog[0];
    setFormChannel(first?.name || "rpm");
    setFormType("dial");
    setFormSize("normal");
    setFormLabel("");
    setFormUnit(first?.unit || "");
    setFormMin(String(first?.min_val ?? 0));
    setFormMax(String(first?.max_val ?? 100));
    setFormWarn("");
    setFormDanger("");
    setFormTarget("");
    setModalOpen(true);
  };

  const openEditModal = (idx: number) => {
    const g = gauges[idx];
    setEditIndex(idx);
    setFormChannel(g.channel);
    setFormType(g.type);
    setFormSize(g.size);
    setFormLabel(g.label);
    setFormUnit(g.unit);
    setFormMin(String(g.min));
    setFormMax(String(g.max));
    setFormWarn(g.warn != null ? String(g.warn) : "");
    setFormDanger(g.danger != null ? String(g.danger) : "");
    setFormTarget(g.target != null ? String(g.target) : "");
    setModalOpen(true);
  };

  const handleSaveGauge = (e: FormEvent) => {
    e.preventDefault();
    const chMeta = catalog.find((c) => c.name === formChannel);
    const nextGauge: GaugeConfig = {
      id: editIndex >= 0 ? gauges[editIndex].id : `g_${Date.now()}`,
      channel: formChannel,
      label: formLabel.trim() || chMeta?.label.toUpperCase() || formChannel.toUpperCase(),
      unit: formUnit.trim() || chMeta?.unit || "",
      type: formType,
      size: formSize,
      min: Number(formMin) || 0,
      max: Number(formMax) || 100,
      warn: formWarn !== "" ? Number(formWarn) : null,
      danger: formDanger !== "" ? Number(formDanger) : null,
      target: formTarget !== "" ? Number(formTarget) : null,
    };
    setGauges((prev) =>
      editIndex >= 0 ? prev.map((g, i) => (i === editIndex ? nextGauge : g)) : [...prev, nextGauge]
    );
    setModalOpen(false);
  };

  const toggleFullscreen = () => {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  };

  return (
    <section className="live-dashboard-workspace">
      <div className="live-dash-toolbar">
        <div className="dash-toolbar-left">
          <span className="toolbar-label">PRESET:</span>
          <div className="preset-pill-group">
            {PRESET_TABS.map((tab) => (
              <button
                key={tab.key}
                type="button"
                className={`preset-pill ${preset === tab.key ? "active" : ""}`}
                onClick={() => selectPreset(tab.key)}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="dash-toolbar-center">
          <div className="status-pill watcher" title="Live CAN Telemetry Frame Rate">
            <span className="status-dot green" />
            <span>CAN {fps} fps</span>
          </div>
          <div className="badge">{gauges.length} Gauges Loaded</div>
        </div>

        <div className="dash-toolbar-right">
          <button
            type="button"
            className={`header-btn ${recording ? "cta-btn" : "secondary-btn"}`}
            onClick={toggleRecording}
            title={recording ? "Stop recording live CAN pass to SQLite" : "Record live CAN telemetry pass to SQLite for CSV export"}
          >
            <span>{recording ? "⏹" : "⏺"}</span> <span>{recording ? "Stop Rec" : "Rec Pass"}</span>
          </button>
          <div className="history-dropdown-wrapper">
            <button
              type="button"
              className="header-btn secondary-btn"
              onClick={toggleSessionsDropdown}
              title="Download recorded live CAN passes as CSV"
            >
              <span>📋</span> <span>Passes</span>
            </button>
            {sessionsOpen && (
              <div className="history-dropdown">
                <div className="history-dropdown-header">
                  <strong>RECORDED CAN PASSES</strong>
                  <span className="history-hint">Download CSV</span>
                </div>
                <div className="history-list">
                  {sessions.length === 0 ? (
                    <div className="history-item">No recorded passes yet</div>
                  ) : (
                    sessions.slice(0, 15).map((s) => (
                      <a
                        key={s.id}
                        href={`/api/log/export/${s.id}`}
                        download={`holley_session_${s.id}.csv`}
                        className="history-item"
                        style={{ textDecoration: "none", color: "#e5e7eb" }}
                        onClick={() => setSessionsOpen(false)}
                      >
                        <strong>{s.name || `Session #${s.id}`}</strong>
                        <span>⬇️ CSV</span>
                      </a>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>
          <button
            type="button"
            className={`header-btn secondary-btn ${peakHold ? "active-pill" : ""}`}
            onClick={() => setPeakHold((v) => !v)}
            title="Show session Min / Peak Recall values on every gauge tile"
          >
            <span>📈</span> <span>{peakHold ? "Peak Hold ON" : "Peak Hold"}</span>
          </button>
          {peakHold && (
            <button
              type="button"
              className="header-btn icon-btn"
              onClick={() => setPeaks({})}
              title="Reset recorded Min / Peak values"
            >
              <span>↺</span>
            </button>
          )}
          <button type="button" className="header-btn secondary-btn" onClick={openAddModal}>
            <span>➕</span> <span>Add Gauge</span>
          </button>
          <button
            type="button"
            className="header-btn secondary-btn"
            onClick={() => setEditMode((v) => !v)}
          >
            <span>✏️</span> <span>{editMode ? "Done Editing" : "Edit Layout"}</span>
          </button>
          <button
            type="button"
            className="header-btn cta-btn"
            onClick={() => {
              saveCustomPreset(gauges);
              setPreset("custom");
              try {
                localStorage.setItem(LIVE_DASH_PRESET_KEY, "custom");
              } catch {
                // ignore storage errors
              }
            }}
          >
            <span>💾</span> <span>Save Custom</span>
          </button>
          <button
            type="button"
            className="header-btn icon-btn"
            onClick={() => selectPreset(preset === "custom" ? "drag" : preset)}
            title="Reset layout to preset defaults"
          >
            <span>🔄</span>
          </button>
          <button
            type="button"
            className="header-btn icon-btn"
            onClick={toggleFullscreen}
            title="Toggle Fullscreen"
          >
            <span>⛶</span>
          </button>
        </div>
      </div>

      <PrePassChecklist channels={channels} />

      <div className="gauge-grid-container">
        <div className="gauge-grid">
          {gauges.map((g, idx) => (
            <GaugeTile
              key={g.id}
              config={g}
              live={channels[g.channel]}
              history={historyRef.current[g.channel] || []}
              peak={peakHold ? peaks[g.channel] : undefined}
              editMode={editMode}
              onEdit={() => openEditModal(idx)}
              onDelete={() => setGauges((prev) => prev.filter((_, i) => i !== idx))}
            />
          ))}
        </div>
      </div>

      {modalOpen && (
        <div className="cell-modal">
          <div className="cell-modal-backdrop" onClick={() => setModalOpen(false)} />
          <div className="cell-modal-content" style={{ maxWidth: 580 }}>
            <div className="cell-modal-header">
              <div className="cell-modal-title-group">
                <span className="modal-icon">⚙️</span>
                <h3>{editIndex >= 0 ? "Edit Live Gauge" : "Add Live Gauge"}</h3>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setModalOpen(false)}
              >
                &times;
              </button>
            </div>
            <form className="gauge-form-body" onSubmit={handleSaveGauge}>
              <div className="gauge-form-group">
                <label className="cfg-label">CAN Telemetry Channel ({catalog.length} Available)</label>
                <select
                  className="cfg-select"
                  value={formChannel}
                  onChange={(e) => setFormChannel(e.target.value)}
                >
                  {catalog.map((ch) => (
                    <option key={ch.name} value={ch.name}>
                      [{ch.category}] {ch.label} ({ch.unit || "raw"})
                    </option>
                  ))}
                </select>
              </div>
              <div className="gauge-form-grid-2">
                <div className="gauge-form-group">
                  <label className="cfg-label">Visual Display Style</label>
                  <select
                    className="cfg-select"
                    value={formType}
                    onChange={(e) => setFormType(e.target.value as GaugeStyle)}
                  >
                    <option value="dial">Radial Swept Dial</option>
                    <option value="bar">Linear Level Bar</option>
                    <option value="stat">Digital Stat Box</option>
                    <option value="chart">Rolling Sparkline Waveform</option>
                  </select>
                </div>
                <div className="gauge-form-group">
                  <label className="cfg-label">Tile Grid Span</label>
                  <select
                    className="cfg-select"
                    value={formSize}
                    onChange={(e) => setFormSize(e.target.value as GaugeSize)}
                  >
                    <option value="normal">Standard (1×1)</option>
                    <option value="wide">Wide (2×1)</option>
                    <option value="large">Hero Large (2×2)</option>
                  </select>
                </div>
              </div>
              <div className="gauge-form-group">
                <label className="cfg-label">Custom Display Label</label>
                <input
                  type="text"
                  className="cfg-input"
                  value={formLabel}
                  onChange={(e) => setFormLabel(e.target.value)}
                  placeholder="e.g. BOOST PRESSURE"
                />
              </div>
              <div className="gauge-form-grid-2">
                <div className="gauge-form-group">
                  <label className="cfg-label">Scale Min</label>
                  <input
                    type="number"
                    step="any"
                    className="cfg-input"
                    value={formMin}
                    onChange={(e) => setFormMin(e.target.value)}
                  />
                </div>
                <div className="gauge-form-group">
                  <label className="cfg-label">Scale Max</label>
                  <input
                    type="number"
                    step="any"
                    className="cfg-input"
                    value={formMax}
                    onChange={(e) => setFormMax(e.target.value)}
                  />
                </div>
              </div>
              <div className="gauge-form-grid-2">
                <div className="gauge-form-group">
                  <label className="cfg-label">Warn Threshold</label>
                  <input
                    type="number"
                    step="any"
                    className="cfg-input"
                    value={formWarn}
                    onChange={(e) => setFormWarn(e.target.value)}
                  />
                </div>
                <div className="gauge-form-group">
                  <label className="cfg-label">Danger Threshold</label>
                  <input
                    type="number"
                    step="any"
                    className="cfg-input"
                    value={formDanger}
                    onChange={(e) => setFormDanger(e.target.value)}
                  />
                </div>
              </div>
              <div className="gauge-form-grid-2">
                <div className="gauge-form-group">
                  <label className="cfg-label">Target Marker</label>
                  <input
                    type="number"
                    step="any"
                    className="cfg-input"
                    value={formTarget}
                    onChange={(e) => setFormTarget(e.target.value)}
                  />
                </div>
                <div className="gauge-form-group">
                  <label className="cfg-label">Unit Override</label>
                  <input
                    type="text"
                    className="cfg-input"
                    value={formUnit}
                    onChange={(e) => setFormUnit(e.target.value)}
                  />
                </div>
              </div>
              <div className="cell-modal-footer" style={{ paddingLeft: 0, paddingRight: 0, marginTop: 16 }}>
                <button type="submit" className="header-btn cta-btn">
                  Save Gauge
                </button>
                <button
                  type="button"
                  className="header-btn secondary-btn"
                  onClick={() => setModalOpen(false)}
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}
