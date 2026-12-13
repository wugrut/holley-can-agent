import { useEffect, useState } from "react";
import type { ReplayDataPayload } from "../types/api";

interface ReplayBarProps {
  replay: ReplayDataPayload;
  frameIndex: number;
  onFrameIndexChange: (idx: number) => void;
  onExit: () => void;
}

export function ReplayBar({ replay, frameIndex, onFrameIndexChange, onExit }: ReplayBarProps) {
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState<number>(1);
  const total = replay.frames.length;
  const current = replay.frames[Math.min(frameIndex, Math.max(0, total - 1))];

  useEffect(() => {
    if (!playing || total < 2) return;
    const avgStepMs = total > 1 && replay.duration_s > 0
      ? Math.max(25, Math.min(250, (replay.duration_s * 1000) / total))
      : 60;
    const intervalMs = Math.max(20, Math.round(avgStepMs / speed));

    const timer = window.setInterval(() => {
      onFrameIndexChange(frameIndex + 1 >= total ? 0 : frameIndex + 1);
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [playing, speed, frameIndex, total, replay.duration_s, onFrameIndexChange]);

  const rpm = current?.channels.rpm;
  const map = current?.channels.map_kpa;
  const afr = current?.channels.afr_avg ?? current?.channels.afr_left;

  return (
    <div className="replay-bar" role="region" aria-label="Datalog Timeline Replay">
      <div className="replay-bar-left">
        <span className="replay-badge">▶ REPLAY</span>
        <strong className="replay-filename" title={replay.path}>
          {replay.filename}
        </strong>
        <button
          type="button"
          className="header-btn cta-btn compact-pill-btn"
          onClick={() => setPlaying((p) => !p)}
        >
          {playing ? "⏸ Pause" : "▶ Play"}
        </button>
        <select
          className="header-btn secondary-btn compact-pill-btn"
          value={speed}
          onChange={(e) => setSpeed(Number(e.target.value))}
          title="Playback Speed"
        >
          <option value={0.25}>0.25×</option>
          <option value={0.5}>0.5×</option>
          <option value={1}>1×</option>
          <option value={2}>2×</option>
          <option value={4}>4×</option>
        </select>
      </div>

      <div className="replay-bar-center">
        <span className="replay-time">{(current?.t ?? 0).toFixed(1)}s</span>
        <input
          type="range"
          className="replay-scrubber"
          min={0}
          max={Math.max(0, total - 1)}
          value={Math.min(frameIndex, Math.max(0, total - 1))}
          onChange={(e) => {
            setPlaying(false);
            onFrameIndexChange(Number(e.target.value));
          }}
        />
        <span className="replay-time">{replay.duration_s.toFixed(1)}s</span>
      </div>

      <div className="replay-bar-right">
        <span className="replay-live-stats">
          {rpm != null ? `${Math.round(rpm)} RPM` : "--"} •{" "}
          {map != null ? `${Math.round(map)} kPa` : "--"} •{" "}
          {afr != null ? `${afr.toFixed(1)} AFR` : "--"}
        </span>
        <button type="button" className="header-btn secondary-btn compact-pill-btn" onClick={onExit}>
          ✕ Exit Replay
        </button>
      </div>
    </div>
  );
}
