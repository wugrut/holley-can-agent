import type { SafetyAlert } from "../types/api";

interface SafetyBannerProps {
  alerts: SafetyAlert[];
  level: "info" | "warning" | "critical";
  source?: string | null;
}

export function SafetyBanner({ alerts, level, source }: SafetyBannerProps) {
  if (!alerts.length || level === "info") return null;

  return (
    <div
      className={`safety-banner ${level === "critical" ? "critical" : "warning"}`}
      role="alert"
      aria-live="assertive"
    >
      <div className="safety-banner-head">
        <span className="safety-banner-icon">{level === "critical" ? "🚨" : "⚠️"}</span>
        <strong>{level === "critical" ? "CRITICAL SAFETY ALERT" : "SAFETY WARNING"}</strong>
        {source && <span className="safety-banner-source">{source}</span>}
      </div>
      <ul className="safety-banner-list">
        {alerts.map((alert, i) => (
          <li key={`${alert.message}-${i}`}>{alert.message}</li>
        ))}
      </ul>
    </div>
  );
}
