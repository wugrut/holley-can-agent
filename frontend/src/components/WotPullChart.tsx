import { useEffect, useRef, useState } from "react";
import type { PullComparison, PullScorecard } from "../types/api";

interface WotPullChartProps {
  scorecard?: PullScorecard | null;
  comparison?: PullComparison | null;
}

export function WotPullChart({ scorecard, comparison }: WotPullChartProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [view, setView] = useState<"trace" | "dyno">("trace");
  const trace = scorecard?.trace;
  const dyno = scorecard?.virtual_dyno;
  const hasDyno = Boolean(dyno?.available && dyno.points && dyno.points.length >= 3);

  useEffect(() => {
    if (view === "dyno" && !hasDyno) setView("trace");
  }, [view, hasDyno]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    // Subtle grid lines
    ctx.strokeStyle = "rgba(148, 163, 184, 0.14)";
    ctx.lineWidth = 1;
    for (let g = 1; g < 4; g++) {
      const y = (h / 4) * g;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    const drawSeries = (
      values: number[],
      minV: number,
      maxV: number,
      color: string,
      dashed = false
    ) => {
      const span = Math.max(0.001, maxV - minV);
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = dashed ? 1.5 : 2.2;
      if (dashed) ctx.setLineDash([4, 3]);
      ctx.beginPath();
      values.forEach((v, idx) => {
        const x = (idx / Math.max(1, values.length - 1)) * w;
        const norm = Math.max(0, Math.min(1, (v - minV) / span));
        const y = h - norm * (h - 12) - 6;
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.restore();
    };

    if (view === "dyno" && hasDyno && dyno) {
      const maxVal = Math.max(
        100,
        ...dyno.points.map((p) => Math.max(p.whp, p.wtq))
      ) * 1.1;
      drawSeries(dyno.points.map((p) => p.whp), 0, maxVal, "#e11d2a");
      drawSeries(dyno.points.map((p) => p.wtq), 0, maxVal, "#f59e0b");
      // RPM labels at left / mid / right
      ctx.fillStyle = "#9ca3af";
      ctx.font = "10px monospace";
      const firstRpm = dyno.points[0]?.rpm ?? 0;
      const midRpm = dyno.points[Math.floor(dyno.points.length / 2)]?.rpm ?? 0;
      const lastRpm = dyno.points[dyno.points.length - 1]?.rpm ?? 0;
      ctx.fillText(`${firstRpm} RPM`, 4, h - 3);
      ctx.fillText(`${midRpm} RPM`, w / 2 - 24, h - 3);
      ctx.fillText(`${lastRpm} RPM`, w - 58, h - 3);
      return;
    }

    if (!trace || trace.length < 2) return;
    drawSeries(trace.map((p) => p.rpm ?? 0), 2000, 7200, "#ef4444");
    drawSeries(trace.map((p) => p.boost ?? p.boost_psig ?? 0), 0, 22, "#f59e0b");
    drawSeries(trace.map((p) => p.target_afr ?? 11.5), 10, 15, "#9ca3af", true);
    drawSeries(trace.map((p) => p.afr ?? 11.5), 10, 15, "#f3f4f6");
    drawSeries(trace.map((p) => p.diff_fp ?? 58), 45, 65, "#22c55e");
  }, [trace, dyno, hasDyno, view]);

  if ((!trace || trace.length < 2) && !hasDyno) return null;

  return (
    <div className="pull-chart-wrapper">
      <div className="chart-header">
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span className="chart-title">
            {view === "dyno" ? "🏁 VIRTUAL DYNO (EST. WHP / WTQ)" : "📈 WOT PULL TELEMETRY TRACE"}
          </span>
          {hasDyno && (
            <div className="table-mode-pills">
              <button
                type="button"
                className={`header-btn secondary-btn compact-pill-btn ${view === "trace" ? "active-pill" : ""}`}
                onClick={() => setView("trace")}
              >
                Trace
              </button>
              <button
                type="button"
                className={`header-btn secondary-btn compact-pill-btn ${view === "dyno" ? "active-pill" : ""}`}
                onClick={() => setView("dyno")}
              >
                🏁 Virtual Dyno
              </button>
            </div>
          )}
        </div>
        {view === "dyno" && dyno ? (
          <div className="chart-legend">
            <span className="lg-boost">● Peak {dyno.peak_whp} WHP @ {dyno.peak_whp_rpm}</span>
            <span className="lg-tafr">● Peak {dyno.peak_wtq} WTQ @ {dyno.peak_wtq_rpm}</span>
            <span style={{ color: "#9ca3af" }}>({dyno.weight_lbs} lbs)</span>
          </div>
        ) : (
          <div className="chart-legend">
            <span className="lg-rpm">● RPM</span>
            <span className="lg-boost">● Boost (PSI)</span>
            <span className="lg-afr">● AFR</span>
            <span className="lg-tafr">╌ Target</span>
            <span className="lg-fuel">● Rail Δ</span>
          </div>
        )}
      </div>
      <canvas ref={canvasRef} width={640} height={96} style={{ width: "100%", height: 96 }} />
      {comparison && (
        <div className="compare-box" style={{ marginTop: 6 }}>
          <strong>vs. {comparison.previous_log || "Prev Pull"}:</strong>{" "}
          {comparison.peak_boost_psig != null && (
            <span>Boost {comparison.peak_boost_psig >= 0 ? "+" : ""}{comparison.peak_boost_psig} PSI • </span>
          )}
          {comparison.afr_error != null && (
            <span>
              AFR Err {comparison.afr_error >= 0 ? "+" : ""}{comparison.afr_error}{" "}
              {comparison.afr_error_improved === true ? "(Improved ✅)" : comparison.afr_error_improved === false ? "(Worse ⚠️)" : ""} •{" "}
            </span>
          )}
          {comparison.min_differential_fuel_psi != null && (
            <span>Rail Δ {comparison.min_differential_fuel_psi >= 0 ? "+" : ""}{comparison.min_differential_fuel_psi} PSI</span>
          )}
        </div>
      )}
    </div>
  );
}
