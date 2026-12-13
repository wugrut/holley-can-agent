import { useEffect, useMemo, useRef, useState } from "react";
import type { LiveChannel, TuneRevision, VeCell, VeMatrixPayload } from "../types/api";
import { CellDetailModal } from "./CellDetailModal";
import { WotPullChart } from "./WotPullChart";

interface VeOptimizerPanelProps {
  matrix: VeMatrixPayload | null;
  channels: Record<string, LiveChannel>;
  includeLearn: boolean;
  boostExtrapolate: boolean;
  revisions: TuneRevision[];
  onToggleIncludeLearn: (checked: boolean) => void;
  onToggleBoostExtrapolate: (checked: boolean) => void;
  onResetOptimizer: () => void;
  onOpenTunePicker: () => void;
  onSmoothCells: (cells: Array<[number, number]>) => Promise<void>;
  onNudgeCells: (cells: Array<[number, number]>, pctDelta: number) => Promise<void>;
  onExportTerx: (applyKnockSparkPull: boolean) => Promise<void>;
  onRevertRevision: (id: string) => void;
  onAskGemini: (prompt: string) => void;
}

function findBracketIndices(axis: number[], value: number): { nearest: number; lo: number; hi: number } {
  if (axis.length === 0) return { nearest: -1, lo: -1, hi: -1 };
  let nearest = 0;
  let bestDist = Math.abs(axis[0] - value);
  for (let i = 1; i < axis.length; i++) {
    const d = Math.abs(axis[i] - value);
    if (d < bestDist) {
      bestDist = d;
      nearest = i;
    }
  }
  const ascending = axis.length < 2 || axis[axis.length - 1] >= axis[0];
  let lo = nearest;
  let hi = nearest;
  for (let i = 0; i < axis.length - 1; i++) {
    const a = axis[i];
    const b = axis[i + 1];
    if (ascending ? value >= a && value <= b : value <= a && value >= b) {
      lo = i;
      hi = i + 1;
      break;
    }
  }
  return { nearest, lo, hi };
}

function terminatorXRainbowColor(norm: number, reverse = false): string {
  // Exact Terminator X V3 2D table spectrum:
  // 0.0 -> Red (0deg) -> Orange -> Yellow -> Green (120deg) -> Cyan (185deg) -> Blue (235deg) -> Violet (280deg)
  const t = Math.max(0, Math.min(1, reverse ? 1 - norm : norm));
  const hue = t * 280;
  return `hsl(${hue.toFixed(0)}, 92%, 52%)`;
}

function cellClass(cell: VeCell): string {
  if (cell.projected) return "ve-cell projected";
  if (cell.hits === 0) return "ve-cell empty";
  if (cell.confidence === "low") return "ve-cell low";
  if (cell.correction_pct > 1.0) return "ve-cell lean";
  if (cell.correction_pct < -1.0) return "ve-cell rich";
  return "ve-cell ok";
}

export function VeOptimizerPanel({
  matrix,
  channels,
  includeLearn,
  boostExtrapolate,
  revisions,
  onToggleIncludeLearn,
  onToggleBoostExtrapolate,
  onResetOptimizer,
  onOpenTunePicker,
  onSmoothCells,
  onNudgeCells,
  onExportTerx,
  onRevertRevision,
  onAskGemini,
}: VeOptimizerPanelProps) {
  const [historyOpen, setHistoryOpen] = useState(false);
  const [tableView, setTableView] = useState<"ve" | "spark">("ve");
  const [colorMode, setColorMode] = useState<"terminator" | "trim">("terminator");
  const [applyKnockSpark, setApplyKnockSpark] = useState(false);
  const [editBusy, setEditBusy] = useState(false);
  const [selectedCell, setSelectedCell] = useState<VeCell | null>(null);
  const [selAnchor, setSelAnchor] = useState<{ m: number; r: number } | null>(null);
  const [selEnd, setSelEnd] = useState<{ m: number; r: number } | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const dragMovedRef = useRef(false);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    const onMouseUp = () => setIsDragging(false);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSelAnchor(null);
        setSelEnd(null);
      }
    };
    window.addEventListener("mouseup", onMouseUp);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mouseup", onMouseUp);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const selBounds = useMemo(() => {
    if (!selAnchor || !selEnd) return null;
    return {
      mMin: Math.min(selAnchor.m, selEnd.m),
      mMax: Math.max(selAnchor.m, selEnd.m),
      rMin: Math.min(selAnchor.r, selEnd.r),
      rMax: Math.max(selAnchor.r, selEnd.r),
    };
  }, [selAnchor, selEnd]);

  const selectedCells = useMemo(() => {
    if (!selBounds || !matrix) return [] as VeCell[];
    const list: VeCell[] = [];
    for (let m = selBounds.mMin; m <= selBounds.mMax; m++) {
      const row = matrix.rows[m];
      if (!row) continue;
      for (let r = selBounds.rMin; r <= selBounds.rMax; r++) {
        const c = row.cells[r];
        if (c) list.push(c);
      }
    }
    return list;
  }, [selBounds, matrix]);

  const selectedCoords = useMemo(() => {
    if (!selBounds) return [] as Array<[number, number]>;
    const coords: Array<[number, number]> = [];
    for (let m = selBounds.mMin; m <= selBounds.mMax; m++) {
      for (let r = selBounds.rMin; r <= selBounds.rMax; r++) {
        coords.push([m, r]);
      }
    }
    return coords;
  }, [selBounds]);

  const handleSmooth = async (coords: Array<[number, number]>) => {
    setEditBusy(true);
    try {
      await onSmoothCells(coords);
      showToast(coords.length ? `Smoothed ${coords.length} selected VE cells` : "Smoothed full 16×16 VE table");
    } finally {
      setEditBusy(false);
    }
  };

  const handleNudge = async (pct: number) => {
    if (!selectedCoords.length) return;
    setEditBusy(true);
    try {
      await onNudgeCells(selectedCoords, pct);
      showToast(`Nudged ${selectedCoords.length} cells by ${pct > 0 ? "+" : ""}${pct}%`);
    } finally {
      setEditBusy(false);
    }
  };

  const askGeminiAboutSelection = () => {
    if (selectedCells.length === 0) return;
    const maps = selectedCells.map((c) => c.map_kpa);
    const rpms = selectedCells.map((c) => c.rpm);
    const minMap = Math.min(...maps);
    const maxMap = Math.max(...maps);
    const minRpm = Math.min(...rpms);
    const maxRpm = Math.max(...rpms);
    const totalHits = selectedCells.reduce((s, c) => s + c.hits, 0);
    const touched = selectedCells.filter((c) => c.hits > 0 || c.projected);
    const avgTrim =
      touched.length > 0
        ? touched.reduce((s, c) => s + c.correction_pct, 0) / touched.length
        : 0;
    const fpWarnCount = selectedCells.filter((c) => c.fp_warning).length;
    const maxKnock = Math.max(...selectedCells.map((c) => c.knock_deg || 0));

    const cellLines = selectedCells
      .slice(0, 32)
      .map(
        (c) =>
          `${c.map_kpa}kPa/${c.rpm}RPM: base=${c.base_ve.toFixed(1)}->rec=${c.recommended_ve.toFixed(1)} (${c.correction_pct >= 0 ? "+" : ""}${c.correction_pct.toFixed(1)}%, hits=${c.hits}${c.projected ? ", projected" : ""}${c.afr_avg != null ? `, AFR=${c.afr_avg.toFixed(2)}/${c.target_afr?.toFixed(2) ?? "?"}` : ""})`
      )
      .join("; ");

    const prompt =
      `Analyze this selected ${selectedCells.length}-cell VE region (${minMap}-${maxMap} kPa × ${minRpm}-${maxRpm} RPM): ` +
      `total steady hits=${totalHits}, avg trim=${avgTrim >= 0 ? "+" : ""}${avgTrim.toFixed(1)}%, ` +
      `fuel-pressure warnings=${fpWarnCount}, max knock=${maxKnock.toFixed(1)}°. ` +
      `Evaluate fueling trend, table smoothness, safety margin, and what to adjust next. ` +
      `Cells: ${cellLines}`;
    onAskGemini(prompt);
  };

  const showToast = (msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 2500);
  };

  const copyText = async (text: string, label: string, requireCriticalConfirm = false) => {
    if (requireCriticalConfirm && matrix?.safety_level === "critical") {
      const ok = window.confirm(
        "⚠️ CRITICAL SAFETY ALERT ACTIVE (lean under boost or fuel pressure collapse).\n\n" +
          "Fix hardware/fuel delivery before applying VE trims. Copy table to clipboard anyway?"
      );
      if (!ok) return;
    }
    await navigator.clipboard.writeText(text);
    showToast(`Copied ${label} to clipboard`);
  };

  const leanCount =
    matrix?.rows.reduce(
      (acc, row) => acc + row.cells.filter((c) => c.hits > 0 && c.correction_pct > 1.0).length,
      0
    ) ?? 0;
  const richCount =
    matrix?.rows.reduce(
      (acc, row) => acc + row.cells.filter((c) => c.hits > 0 && c.correction_pct < -1.0).length,
      0
    ) ?? 0;

  const latest = matrix?.latest_scorecard;
  const activeTuneName = matrix?.loaded_terx_path
    ? matrix.loaded_terx_path.split(/[\\/]/).pop()
    : "Default Base VE";

  const liveRpm = channels.rpm?.value;
  const liveMap = channels.map_kpa?.value;
  const liveAfr = channels.afr_avg?.value;
  const liveActive =
    typeof liveRpm === "number" &&
    typeof liveMap === "number" &&
    Number.isFinite(liveRpm) &&
    Number.isFinite(liveMap) &&
    liveRpm > 50;

  const tableRange = useMemo(() => {
    const vals: number[] = [];
    for (const row of matrix?.rows || []) {
      for (const c of row.cells) {
        const v = tableView === "ve" ? c.recommended_ve : c.spark_deg;
        if (typeof v === "number" && Number.isFinite(v)) vals.push(v);
      }
    }
    if (vals.length === 0) return { min: 0, max: 100 };
    const min = Math.min(...vals);
    const max = Math.max(...vals);
    return { min, max: max > min ? max : min + 1 };
  }, [matrix, tableView]);

  const liveTrace = useMemo(() => {
    if (!liveActive || !matrix || !matrix.rows.length || !matrix.rpm_axis.length) {
      return null;
    }
    const mapAxis = matrix.rows.map((r) => r.map_kpa);
    const rpmIdx = findBracketIndices(matrix.rpm_axis, liveRpm!);
    const mapIdx = findBracketIndices(mapAxis, liveMap!);
    return {
      rpmNearest: rpmIdx.nearest,
      rpmLo: rpmIdx.lo,
      rpmHi: rpmIdx.hi,
      mapNearest: mapIdx.nearest,
      mapLo: mapIdx.lo,
      mapHi: mapIdx.hi,
    };
  }, [liveActive, liveRpm, liveMap, matrix]);

  return (
    <section className="panel optimizer-panel">
      <div className="panel-header">
        <div className="panel-title-group">
          <div className="table-mode-pills">
            <button
              type="button"
              className={`header-btn secondary-btn ${tableView === "ve" ? "active-pill" : ""}`}
              onClick={() => setTableView("ve")}
            >
              ⛽ 16×16 Fuel VE
            </button>
            <button
              type="button"
              className={`header-btn secondary-btn ${tableView === "spark" ? "active-pill" : ""}`}
              onClick={() => setTableView("spark")}
              title="View Base Spark Timing from loaded .terx overlaid with logged Knock Retard"
            >
              ⚡ Spark &amp; Knock
            </button>
          </div>
        </div>
        <div className="panel-controls">
          <button
            type="button"
            className={`header-btn secondary-btn ${!matrix?.loaded_terx_path ? "open-tune-highlight" : ""}`}
            onClick={onOpenTunePicker}
            title="Open or switch your Holley Terminator X (.terx) calibration file"
          >
            <span>{matrix?.loaded_terx_path ? "📁" : "📂"}</span>{" "}
            <span>{matrix?.loaded_terx_path ? activeTuneName : "Open Tune (.terx)"}</span>
          </button>

          <div className="history-dropdown-wrapper">
            <button
              type="button"
              className="header-btn secondary-btn"
              onClick={() => setHistoryOpen((v) => !v)}
              title="Restore an earlier tuning snapshot from this session"
            >
              <span>⏱️</span> <span>History ({revisions.length})</span>
            </button>
            {historyOpen && (
              <div className="history-dropdown">
                <div className="history-dropdown-header">
                  <strong>SESSION REVISIONS</strong>
                  <span className="history-hint">Click to restore</span>
                </div>
                <div className="history-list">
                  {revisions.length === 0 ? (
                    <div className="history-item">No revisions yet</div>
                  ) : (
                    revisions.map((rev) => (
                      <button
                        key={rev.id}
                        type="button"
                        className="history-item"
                        onClick={() => {
                          onRevertRevision(rev.id);
                          setHistoryOpen(false);
                        }}
                      >
                        <strong>{rev.label || rev.source || rev.id}</strong>
                        <span>{rev.cells_touched ?? 0} cells</span>
                      </button>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            className="header-btn icon-btn"
            onClick={onResetOptimizer}
            title="Reset accumulator cells"
          >
            <span>🗑️</span>
          </button>
        </div>
      </div>

      {/* Slim Dedicated Table Options Toolbar */}
      <div className="table-toolbar">
        <div className="table-toolbar-left">
          <button
            type="button"
            className="header-btn secondary-btn compact-pill-btn"
            onClick={() => setColorMode((m) => (m === "terminator" ? "trim" : "terminator"))}
            title="Toggle between Terminator X V3 Rainbow Value Heatmap and Lean/Rich Trim Heatmap"
          >
            {colorMode === "terminator" ? "🌈 Value Map" : "🎯 Trim Map"}
          </button>
          <label className="toggle-control compact-toggle" title="Fold ECU Fuel Learn % and Closed Loop % into Base VE recommendations">
            <input
              type="checkbox"
              checked={includeLearn}
              onChange={(e) => onToggleIncludeLearn(e.target.checked)}
            />
            <span>Fold Fuel Learn %</span>
          </label>
          <label
            className="toggle-control compact-toggle"
            title="Carry positive (add-fuel) trims upward into unvisited boost rows (>105 kPa) so boost spikes land rich instead of lean. Never pulls fuel."
          >
            <input
              type="checkbox"
              checked={boostExtrapolate}
              onChange={(e) => onToggleBoostExtrapolate(e.target.checked)}
            />
            <span>🛡️ Boost Safety (+Fuel)</span>
          </label>
          <button
            type="button"
            className="header-btn secondary-btn compact-pill-btn"
            disabled={editBusy || !matrix}
            onClick={() => handleSmooth(selectedCoords)}
            title="Apply Terminator X-style 2D neighbor smoothing to selected cells (or full 16×16 table if none selected)"
          >
            🌊 {selectedCoords.length >= 2 ? `Smooth (${selectedCoords.length})` : "Smooth Table"}
          </button>
        </div>
        <span className="table-hint">Click cell to inspect • Drag or Shift+Click to smooth, nudge, or ask AI</span>
      </div>

      <div className="scorecard-box">
        <div className="scorecard-header">
          <span className="scorecard-flag">🏁</span>
          <strong>CO-DRIVER POST-PULL VERDICT</strong>
          <span className="badge">{latest ? latest.verdict || "Analyzed" : "Waiting for Pull"}</span>
          <span className={`live-trace-pill ${liveActive ? "active" : ""}`}>
            {liveActive
              ? `🟢 LIVE: ${Math.round(liveRpm!)} RPM • ${liveMap!.toFixed(0)} kPa${typeof liveAfr === "number" ? ` • ${liveAfr.toFixed(1)} AFR` : ""}`
              : "⚪ LIVE TRACE IDLE"}
          </span>
        </div>
        <div className="scorecard-details">
          {latest ? (
            <>
              Peak <strong>{(latest.peak_boost_psig ?? 0).toFixed(1)} PSI</strong> @{" "}
              <strong>{Math.round(latest.peak_rpm ?? 0)} RPM</strong> • AFR{" "}
              <strong>{(latest.avg_afr ?? 0).toFixed(2)}</strong> vs Target{" "}
              <strong>{(latest.target_afr ?? 0).toFixed(2)}</strong> • Min Rail Delta{" "}
              <strong>{(latest.min_differential_fuel_psi ?? 0).toFixed(1)} PSI</strong> • Max IDC{" "}
              <strong>{(latest.max_injector_duty_pct ?? 0).toFixed(1)}%</strong>
            </>
          ) : (
            <span className="onboarding-steps">
              <strong>1.</strong> Open your <code>.terx</code> tune above, then connect CAN or drop a <code>.dl/.dlz</code> log
              &nbsp;→&nbsp; <strong>2.</strong> Review highlighted trims or drag-select cells for AI
              &nbsp;→&nbsp; <strong>3.</strong> Save <code>.terx</code> or Copy (<code>Ctrl+V</code>) into Terminator X.
            </span>
          )}
        </div>
        <WotPullChart scorecard={latest} comparison={matrix?.pull_comparison} />
      </div>

      <div className="optimizer-metrics-bar">
        <div className="metric-item">
          <span className="metric-label">STEADY-STATE SAMPLES</span>
          <span className="metric-val">{matrix?.total_samples ?? 0}</span>
        </div>
        <div className="metric-item">
          <span className="metric-label">CELLS POPULATED</span>
          <span className="metric-val">{matrix?.cells_populated ?? 0} / 256</span>
        </div>
        <div className="metric-item">
          <span className="metric-label">LEAN CELLS (ADD)</span>
          <span className="metric-val green">{leanCount}</span>
        </div>
        <div className="metric-item">
          <span className="metric-label">RICH CELLS (TRIM)</span>
          <span className="metric-val orange">{richCount}</span>
        </div>
        <div className="metric-item">
          <span className="metric-label">LOW-CONF (HELD)</span>
          <span className="metric-val">{matrix?.low_confidence_cells ?? 0}</span>
        </div>
        <div className="metric-item">
          <span className="metric-label">LAST SOURCE</span>
          <span className="metric-val">{matrix?.last_source || "None"}</span>
        </div>
      </div>

      {matrix?.tune_mismatch_warning && (
        <div className="tune-mismatch-banner" role="alert">
          ⚠️ {matrix.tune_mismatch_warning}
        </div>
      )}

      {selectedCells.length >= 2 && (
        <div className="selection-action-bar">
          <span>
            <strong>{selectedCells.length} cells selected</strong> (
            {Math.min(...selectedCells.map((c) => c.map_kpa))}–
            {Math.max(...selectedCells.map((c) => c.map_kpa))} kPa ×{" "}
            {Math.min(...selectedCells.map((c) => c.rpm))}–
            {Math.max(...selectedCells.map((c) => c.rpm))} RPM •{" "}
            {selectedCells.reduce((s, c) => s + c.hits, 0)} hits)
          </span>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <button
              type="button"
              className="header-btn secondary-btn compact-pill-btn"
              disabled={editBusy}
              onClick={() => handleSmooth(selectedCoords)}
              title="Smooth this selected region using 2D neighbor blending"
            >
              🌊 Smooth
            </button>
            <button
              type="button"
              className="header-btn secondary-btn compact-pill-btn"
              disabled={editBusy}
              onClick={() => handleNudge(-2)}
              title="Trim selected VE cells by -2%"
            >
              -2%
            </button>
            <button
              type="button"
              className="header-btn secondary-btn compact-pill-btn"
              disabled={editBusy}
              onClick={() => handleNudge(-1)}
              title="Trim selected VE cells by -1%"
            >
              -1%
            </button>
            <button
              type="button"
              className="header-btn secondary-btn compact-pill-btn"
              disabled={editBusy}
              onClick={() => handleNudge(1)}
              title="Add +1% fuel to selected VE cells"
            >
              +1%
            </button>
            <button
              type="button"
              className="header-btn secondary-btn compact-pill-btn"
              disabled={editBusy}
              onClick={() => handleNudge(2)}
              title="Add +2% fuel to selected VE cells"
            >
              +2%
            </button>
            <button type="button" className="header-btn cta-btn" onClick={askGeminiAboutSelection}>
              ✨ Ask Gemini ({selectedCells.length})
            </button>
            <button
              type="button"
              className="header-btn secondary-btn"
              onClick={() => {
                setSelAnchor(null);
                setSelEnd(null);
              }}
            >
              Clear
            </button>
          </div>
        </div>
      )}

      <div className="ve-table-wrapper" style={{ userSelect: "none" }}>
        <table className="ve-table">
          <thead>
            <tr>
              <th>MAP \ RPM</th>
              {(matrix?.rpm_axis || []).map((rpm, rIdx) => (
                <th
                  key={rpm}
                  className={liveTrace && liveTrace.rpmNearest === rIdx ? "ve-axis-live" : undefined}
                >
                  {rpm}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(matrix?.rows || []).map((row, mIdx) => (
              <tr key={row.map_kpa}>
                <th className={liveTrace && liveTrace.mapNearest === mIdx ? "ve-axis-live" : undefined}>
                  {row.map_kpa}
                  {row.boost_psig > 0 ? ` (${row.boost_psig}p)` : ""}
                </th>
                {row.cells.map((cell, rIdx) => {
                  const isPrimary =
                    liveTrace !== null && liveTrace.mapNearest === mIdx && liveTrace.rpmNearest === rIdx;
                  const isBracket =
                    !isPrimary &&
                    liveTrace !== null &&
                    (mIdx === liveTrace.mapLo || mIdx === liveTrace.mapHi) &&
                    (rIdx === liveTrace.rpmLo || rIdx === liveTrace.rpmHi);
                  const isSelected =
                    selBounds !== null &&
                    mIdx >= selBounds.mMin &&
                    mIdx <= selBounds.mMax &&
                    rIdx >= selBounds.rMin &&
                    rIdx <= selBounds.rMax;
                  const liveCls = isPrimary
                    ? " ve-cell-live-primary"
                    : isBracket
                    ? " ve-cell-live-bracket"
                    : "";
                  const selCls = isSelected ? " ve-cell-selected" : "";
                  const sparkKnockCls =
                    tableView === "spark"
                      ? cell.knock_deg >= 1.5
                        ? "ve-cell rich"
                        : cell.spark_deg != null
                        ? "ve-cell ok"
                        : "ve-cell empty"
                      : cellClass(cell);
                  const numericVal = tableView === "ve" ? cell.recommended_ve : cell.spark_deg;
                  const useRainbow =
                    colorMode === "terminator" &&
                    typeof numericVal === "number" &&
                    Number.isFinite(numericVal);
                  const normVal = useRainbow
                    ? (numericVal - tableRange.min) / (tableRange.max - tableRange.min)
                    : 0;
                  // Terminator X V3: Spark = Red(low boost timing) -> Violet(high vac timing); VE = Violet(low) -> Red(high)
                  const rainbowBg = useRainbow
                    ? terminatorXRainbowColor(normVal, tableView === "ve")
                    : undefined;
                  const cellInlineStyle = isPrimary
                    ? { backgroundColor: "#e11d2a", color: "#ffffff" }
                    : isSelected
                    ? { backgroundColor: "#111827", color: "#ffffff" }
                    : rainbowBg
                    ? { backgroundColor: rainbowBg, color: "#09090b" }
                    : undefined;
                  return (
                    <td
                      key={`${cell.map_kpa}-${cell.rpm}`}
                      className={`${useRainbow ? "ve-cell ve-cell-terx" : sparkKnockCls}${liveCls}${selCls}`}
                      style={cellInlineStyle}
                      onMouseDown={(e) => {
                        if (e.button !== 0) return;
                        if (e.shiftKey && selAnchor) {
                          setSelEnd({ m: mIdx, r: rIdx });
                          dragMovedRef.current = true;
                        } else {
                          setSelAnchor({ m: mIdx, r: rIdx });
                          setSelEnd({ m: mIdx, r: rIdx });
                          setIsDragging(true);
                          dragMovedRef.current = false;
                        }
                      }}
                      onMouseEnter={() => {
                        if (isDragging) {
                          setSelEnd({ m: mIdx, r: rIdx });
                          dragMovedRef.current = true;
                        }
                      }}
                      onClick={(e) => {
                        if (e.shiftKey || dragMovedRef.current) return;
                        setSelAnchor(null);
                        setSelEnd(null);
                        setSelectedCell(cell);
                      }}
                      title={`${cell.map_kpa} kPa @ ${cell.rpm} RPM | Hits: ${cell.hits} | Trim: ${cell.correction_pct >= 0 ? "+" : ""}${cell.correction_pct.toFixed(1)}%${cell.spark_deg != null ? ` | Spark: ${cell.spark_deg.toFixed(1)}°` : ""}${cell.knock_deg > 0 ? ` | Knock: -${cell.knock_deg.toFixed(1)}°` : ""} (Drag or Shift+Click to select a group)`}
                    >
                      {tableView === "ve" ? (
                        <>
                          <div className="ve-val">{cell.recommended_ve.toFixed(1)}</div>
                          {(cell.hits > 0 || cell.projected) && (
                            <div className="ve-delta">
                              {cell.correction_pct >= 0 ? "+" : ""}
                              {cell.correction_pct.toFixed(1)}%{cell.projected ? "↗" : cell.limited ? "▲" : ""}
                            </div>
                          )}
                        </>
                      ) : (
                        <>
                          <div className="ve-val">
                            {cell.spark_deg != null ? `${cell.spark_deg.toFixed(1)}°` : "--"}
                          </div>
                          {cell.knock_deg > 0 && (
                            <div className="ve-delta" style={{ color: "#ff4d6d" }}>
                              -{cell.knock_deg.toFixed(1)}°K
                              {cell.suggested_spark_pull_deg ? ` (pull ${cell.suggested_spark_pull_deg}°)` : ""}
                            </div>
                          )}
                        </>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="ve-legend">
        <span><i className="lg lean" /> lean (add fuel)</span>
        <span><i className="lg rich" /> rich (remove fuel)</span>
        <span><i className="lg ok" /> within target</span>
        <span><i className="lg low" /> too few samples</span>
        <span><i className="lg projected" /> projected (+fuel safety ↗)</span>
        <span className="lg-note">▲ = capped at {matrix?.max_step_pct ?? 5}% per pass</span>
        {toast && <span style={{ marginLeft: "auto", color: "#00e676" }}>{toast}</span>}
      </div>

      <div className="ve-action-bar clean-action-bar">
        <div className="action-buttons single-row-actions">
          <button
            type="button"
            className="header-btn cta-btn"
            onClick={async () => {
              await onExportTerx(applyKnockSpark);
              showToast(
                applyKnockSpark
                  ? "Exported .terx tune (+ knock timing pulls)"
                  : "Exported new versioned .terx tune"
              );
            }}
          >
            💾 Save .terx Tune
          </button>
          <label
            className="toggle-control compact-toggle"
            title="Also apply knock-suggested timing pulls into the Base Spark table (Chunk 0x00A1) when saving .terx"
          >
            <input
              type="checkbox"
              checked={applyKnockSpark}
              onChange={(e) => setApplyKnockSpark(e.target.checked)}
            />
            <span>⚡ Pull Knock Timing{(matrix?.knock_cells ?? 0) > 0 ? ` (${matrix?.knock_cells})` : ""}</span>
          </label>
          {tableView === "spark" && matrix?.holley_tsv_spark ? (
            <button
              type="button"
              className="header-btn secondary-btn"
              onClick={() => matrix.holley_tsv_spark && copyText(matrix.holley_tsv_spark, "16×16 Base Spark (Ctrl+V)")}
            >
              📋 Copy Spark (Ctrl+V)
            </button>
          ) : (
            <button
              type="button"
              className="header-btn secondary-btn"
              disabled={!matrix?.holley_tsv_ve}
              onClick={() => matrix && copyText(matrix.holley_tsv_ve, "16×16 Base VE (Ctrl+V)", true)}
            >
              📋 Copy VE (Ctrl+V)
            </button>
          )}
          <button
            type="button"
            className="header-btn secondary-btn"
            disabled={!matrix?.holley_tsv_correction_pct}
            onClick={() => matrix && copyText(matrix.holley_tsv_correction_pct, "% Trims")}
          >
            📋 Copy % Trims
          </button>
          <a
            href="/api/session/export_report"
            download="holley_session_report.html"
            className="header-btn secondary-btn"
            style={{ textDecoration: "none" }}
            title="Download standalone HTML session tuning report"
          >
            📄 Export Report
          </a>
        </div>
        <div className="ve-safety-notice compact-safety-note">
          <span>
            🛡️ Transients (|dTPS/dt| &gt; 25%/s), cold ECT, and high-IAT (&gt;165°F) filtered out • -3 PSI rail-delta interlock active
          </span>
        </div>
      </div>

      <CellDetailModal
        cell={selectedCell}
        onClose={() => setSelectedCell(null)}
        onAskGemini={onAskGemini}
      />
    </section>
  );
}
