import { useEffect, useRef } from "react";
import type { GaugeConfig, LiveChannel } from "../types/api";

interface GaugeTileProps {
  config: GaugeConfig;
  live?: LiveChannel;
  history: number[];
  peak?: { min: number; max: number };
  editMode: boolean;
  onEdit: () => void;
  onDelete: () => void;
}

function formatVal(val: number | undefined): string {
  if (val === undefined || !Number.isFinite(val)) return "--";
  if (Math.abs(val) >= 1000) return Math.round(val).toLocaleString();
  if (Math.abs(val) >= 100) return val.toFixed(0);
  return val.toFixed(1);
}

export function GaugeTile({ config, live, history, peak, editMode, onEdit, onDelete }: GaugeTileProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const value = live?.value;
  const span = Math.max(0.0001, config.max - config.min);
  const pct = value !== undefined ? Math.max(0, Math.min(1, (value - config.min) / span)) : 0;

  let severityClass = "";
  if (value !== undefined) {
    if (config.danger != null && value >= config.danger) severityClass = "state-danger";
    else if (config.warn != null && value >= config.warn) severityClass = "state-warn";
  }

  const fault = live?.circuit_fault;
  const hasFault = fault && fault.healthy === false;

  useEffect(() => {
    if (config.type !== "chart" || !canvasRef.current) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    if (history.length < 2) return;

    ctx.strokeStyle = severityClass === "state-danger" ? "#ff2a38" : severityClass === "state-warn" ? "#f59e0b" : "#e11d2a";
    ctx.lineWidth = 2;
    ctx.beginPath();
    history.forEach((pt, idx) => {
      const x = (idx / Math.max(1, history.length - 1)) * w;
      const norm = Math.max(0, Math.min(1, (pt - config.min) / span));
      const y = h - norm * (h - 8) - 4;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  }, [config.type, config.min, span, history, severityClass]);

  const sizeClass =
    config.size === "wide" ? "gauge-wide" : config.size === "large" ? "gauge-large" : "";

  const arcLen = 220;
  const dashOffset = arcLen * (1 - pct);

  return (
    <div className={`gauge-tile ${sizeClass} ${severityClass} ${editMode ? "editing" : ""}`}>
      <div className="gauge-tile-header">
        <span className="gauge-label">{config.label}</span>
        <div className="gauge-header-right">
          {hasFault && (
            <span className="badge fault-badge" title={fault.label || "Circuit fault"}>
              ⚠️ FAULT
            </span>
          )}
          {editMode && (
            <div className="gauge-edit-actions">
              <button type="button" className="header-btn icon-btn" onClick={onEdit} title="Edit">
                ✏️
              </button>
              <button
                type="button"
                className="header-btn icon-btn"
                onClick={onDelete}
                title="Remove"
              >
                ✕
              </button>
            </div>
          )}
        </div>
      </div>

      {config.type === "dial" && (
        <div className="gauge-dial-wrap">
          <svg viewBox="0 0 180 110" className="gauge-dial-svg">
            <path
              d="M 20 95 A 70 70 0 0 1 160 95"
              fill="none"
              stroke="rgba(255,255,255,0.1)"
              strokeWidth="12"
              strokeLinecap="round"
            />
            <path
              d="M 20 95 A 70 70 0 0 1 160 95"
              fill="none"
              stroke={severityClass === "state-danger" ? "#ff2a38" : severityClass === "state-warn" ? "#f59e0b" : "#e11d2a"}
              strokeWidth="12"
              strokeLinecap="round"
              strokeDasharray={arcLen}
              strokeDashoffset={dashOffset}
            />
          </svg>
          <div className="gauge-value-readout">
            <span className="gauge-num">{formatVal(value)}</span>
            <span className="gauge-unit">{config.unit}</span>
          </div>
        </div>
      )}

      {config.type === "bar" && (
        <div className="gauge-bar-wrap">
          <div className="gauge-value-readout">
            <span className="gauge-num">{formatVal(value)}</span>
            <span className="gauge-unit">{config.unit}</span>
          </div>
          <div className="gauge-bar-track">
            <div className="gauge-bar-fill" style={{ width: `${(pct * 100).toFixed(1)}%` }} />
          </div>
          <div className="gauge-bar-scale">
            <span>{config.min}</span>
            {config.target != null && <span>Target: {config.target}</span>}
            <span>{config.max}</span>
          </div>
        </div>
      )}

      {config.type === "stat" && (
        <div className="gauge-stat-wrap">
          <span className="gauge-num large">{formatVal(value)}</span>
          <span className="gauge-unit">{config.unit}</span>
        </div>
      )}

      {config.type === "chart" && (
        <div className="gauge-chart-wrap">
          <div className="gauge-value-readout">
            <span className="gauge-num">{formatVal(value)}</span>
            <span className="gauge-unit">{config.unit}</span>
          </div>
          <canvas ref={canvasRef} width={260} height={64} className="gauge-sparkline" />
        </div>
      )}

      {peak && (
        <div className="gauge-peak-strip" title="Session Min / Peak Recall">
          <span>MIN {formatVal(peak.min)}</span>
          <span>PEAK {formatVal(peak.max)}</span>
        </div>
      )}
    </div>
  );
}
