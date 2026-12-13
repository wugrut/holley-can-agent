import { useEffect, useMemo, useState } from "react";
import { api } from "../services/api";
import type { DiscoveredDatalogEntry } from "../types/api";

interface DatalogBrowserModalProps {
  open: boolean;
  onClose: () => void;
  onLoadDatalog: (path: string, name: string) => Promise<void>;
  onReplayDatalog: (path: string, name: string) => Promise<void>;
}

function formatDate(mtime?: number): string {
  if (!mtime) return "";
  try {
    return new Date(mtime * 1000).toLocaleString([], {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
  } catch {
    return "";
  }
}

function formatBytes(bytes?: number): string {
  if (!bytes || bytes <= 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function DatalogBrowserModal({
  open,
  onClose,
  onLoadDatalog,
  onReplayDatalog,
}: DatalogBrowserModalProps) {
  const [logs, setLogs] = useState<DiscoveredDatalogEntry[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [busyPath, setBusyPath] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const scan = async () => {
    setLoading(true);
    setErr(null);
    try {
      const res = await api.discoverDatalogs();
      setLogs(res.datalogs || []);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    scan();
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return logs;
    return logs.filter(
      (l) => l.name.toLowerCase().includes(q) || l.path.toLowerCase().includes(q)
    );
  }, [logs, query]);

  if (!open) return null;

  return (
    <div className="cell-modal" role="dialog" aria-modal="true" aria-label="Browse Holley Datalogs">
      <div className="cell-modal-backdrop" onClick={() => !busyPath && onClose()} />
      <div className="cell-modal-content tune-picker-content">
        <div className="cell-modal-header tune-picker-header">
          <div className="cell-modal-title-group">
            <span className="modal-icon">📊</span>
            <div>
              <h3>Holley Datalog Browser (.dl / .dlz)</h3>
              <p className="tune-picker-subtitle">
                Load any saved pass into the 16×16 VE Optimizer or launch Timeline Replay on Live Dash &amp; Studio.
              </p>
            </div>
          </div>
          <button type="button" className="modal-close-btn" disabled={Boolean(busyPath)} onClick={onClose}>
            &times;
          </button>
        </div>

        <div className="tune-picker-body">
          <div className="tune-list-toolbar">
            <span className="tune-list-heading">
              DISCOVERED DATALOGS ({filtered.length}
              {logs.length !== filtered.length ? ` of ${logs.length}` : ""})
            </span>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input
                type="text"
                className="tune-search-input"
                placeholder="Filter datalogs..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              <button
                type="button"
                className="header-btn secondary-btn compact-pill-btn"
                disabled={loading || Boolean(busyPath)}
                onClick={scan}
              >
                {loading ? "⏳" : "🔄 Rescan"}
              </button>
            </div>
          </div>

          {err && <div className="tune-picker-error">⚠️ {err}</div>}

          <div className="tune-picker-list">
            {loading && logs.length === 0 ? (
              <div className="tune-empty-state">Scanning Documents\Holley, Desktop, and Drive for datalogs...</div>
            ) : filtered.length === 0 ? (
              <div className="tune-empty-state">
                <strong>No .dl / .dlz datalogs found.</strong>
                <span>Save a log in Holley Terminator X V3 or drag &amp; drop one onto the AI Copilot panel.</span>
              </div>
            ) : (
              filtered.map((dl) => {
                const isBusy = busyPath === dl.path;
                const folder = dl.path.replace(/[\\/][^\\/]+$/, "").replace(/^[A-Za-z]:\\Users\\[^\\]+\\/i, "~\\");
                return (
                  <div key={dl.path} className="tune-card datalog-browser-row">
                    <div className="tune-card-main">
                      <div className="tune-card-title-row">
                        <span className="tune-card-name">{dl.name}</span>
                      </div>
                      <div className="tune-card-meta">
                        <span className="tune-card-folder" title={dl.path}>
                          📁 {folder}
                        </span>
                        <span>
                          {formatDate(dl.modified)}
                          {dl.size_bytes ? ` • ${formatBytes(dl.size_bytes)}` : ""}
                        </span>
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: 6, flexShrink: 0 }}>
                      <button
                        type="button"
                        className="header-btn secondary-btn compact-pill-btn"
                        disabled={Boolean(busyPath)}
                        onClick={async () => {
                          setBusyPath(dl.path);
                          setErr(null);
                          try {
                            await onLoadDatalog(dl.path, dl.name);
                            onClose();
                          } catch (e) {
                            setErr(e instanceof Error ? e.message : String(e));
                          } finally {
                            setBusyPath(null);
                          }
                        }}
                      >
                        {isBusy ? "⏳" : "📥 Load VE"}
                      </button>
                      <button
                        type="button"
                        className="header-btn cta-btn compact-pill-btn"
                        disabled={Boolean(busyPath)}
                        onClick={async () => {
                          setBusyPath(dl.path);
                          setErr(null);
                          try {
                            await onReplayDatalog(dl.path, dl.name);
                            onClose();
                          } catch (e) {
                            setErr(e instanceof Error ? e.message : String(e));
                          } finally {
                            setBusyPath(null);
                          }
                        }}
                      >
                        ▶ Replay
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        <div className="cell-modal-footer tune-picker-footer">
          <span className="tune-drop-hint">Tip: Replay drives both Live Dash gauges and the 16×16 Live Cell Tracer.</span>
          <button type="button" className="header-btn secondary-btn" disabled={Boolean(busyPath)} onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
