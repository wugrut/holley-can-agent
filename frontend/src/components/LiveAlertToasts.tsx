import type { LiveAlert } from "../types/api";

interface LiveAlertToastsProps {
  alerts: LiveAlert[];
  onDismiss: (id: string) => void;
  onClearAll: () => void;
}

export function LiveAlertToasts({ alerts, onDismiss, onClearAll }: LiveAlertToastsProps) {
  if (alerts.length === 0) return null;

  return (
    <div className="live-alert-toasts" role="status" aria-live="polite">
      {alerts.length > 1 && (
        <button type="button" className="toast-clear-all" onClick={onClearAll}>
          Clear {alerts.length} Alerts
        </button>
      )}
      {alerts.map((a) => (
        <div key={a.id} className={`live-alert-toast sev-${a.severity}`}>
          <div className="toast-body">
            <strong>
              {a.severity === "critical" ? "🚨" : a.severity === "warning" ? "⚠️" : "ℹ️"}{" "}
              {(a.alert_type || "ALERT").replace(/_/g, " ").toUpperCase()}
            </strong>
            <span>{a.message}</span>
          </div>
          <button
            type="button"
            className="toast-close"
            onClick={() => onDismiss(a.id)}
            aria-label="Dismiss alert"
          >
            &times;
          </button>
        </div>
      ))}
    </div>
  );
}
