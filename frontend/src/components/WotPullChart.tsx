import { useEffect, useRef } from "react";
import type { PullComparison, PullScorecard } from "../types/api";

interface WotPullChartProps {
  scorecard?: PullScorecard | null;
  comparison?: PullComparison | null;
}

export function WotPullChart({ scorecard, comparison }: WotPullChartProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const trace = scorecard?.trace;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !trace || trace.length < 2) return;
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
      ctx.lineWidth = dashed ? 1.5 : 2;
      if (dashed) ctx.setLineDash([4, 3]);
      ctx.beginPath();
      values.forEach((v, idx) => {
        const x = (idx / Math.max(1, values.length - 1)) * w;
        const norm = Math.max(0, Math.min(1, (v - minV) / span));
        const y = h - norm * (h - 10) - 5;
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.restore();
    };

    drawSeries(trace.map((p) => p.rpm ?? 0), 2000, 7200, "#00e5ff");
    drawSeries(trace.map((p) => p.boost ?? p.boost_psig ?? 0), 0, 22, "#a855f7");
    drawSeries(trace.map((p) => p.target_afr ?? 11.5), 10, 15, "#94a3b8", true);
    drawSeries(trace.map((p) => p.afr ?? 11.5), 10, 15, "#ffbe0b");
    drawSeries(trace.map((p) => p.diff_fp ?? 58), 45, 65, "#00e676");
  }, [trace]);

  if (!trace || trace.length < 2) return null;

  return (
    <div className="pull-chart-wrapper">
      <div className="chart-header">
        <span className="chart-title">📈 WOT PULL TELEMETRY TRACE</span>
        <div className="chart-legend">
          <span className="lg-rpm">● RPM</span>
          <span className="lg-boost">● Boost (PSI)</span>
          <span className="lg-afr">● AFR</span>
          <span className="lg-tafr">╌ Target</span>
          <span className="lg-fuel">● Rail Δ</span>
        </div>
      </div>
      <canvas ref={canvasRef} width={640} height={92} style={{ width: "100%", height: 92 }} />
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
