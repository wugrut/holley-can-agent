import { useEffect, useMemo, useRef, useState } from "react";
import type { TerxCalibrationSummary } from "../types/api";

interface TunePickerModalProps {
  open: boolean;
  isStartupPrompt: boolean;
  terxList: TerxCalibrationSummary[];
  activeTunePath: string | null;
  recentPaths: string[];
  promptOnStartup: boolean;
  onTogglePromptOnStartup: (enabled: boolean) => void;
  onSelectPath: (path: string) => Promise<void>;
  onUploadFile: (file: File) => Promise<void>;
  onRefreshList: () => Promise<void>;
  onOpenStartupBuilder?: () => void;
  onClose: () => void;
}

function formatModified(mtimeSec: number): string {
  if (!mtimeSec || !Number.isFinite(mtimeSec)) return "";
  try {
    return new Date(mtimeSec * 1000).toLocaleString([], {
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

function formatFileSize(bytes: number): string {
  if (!bytes || bytes <= 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(1)} KB`;
}

function compactFolder(folder: string | undefined, fullPath: string): string {
  const raw = folder || fullPath.replace(/[\\/][^\\/]+$/, "");
  if (!raw) return "";
  // Shorten C:\Users\<name>\ to ~\ for readability while keeping drive letters like G:\My Drive\ intact
  return raw.replace(/^[A-Za-z]:\\Users\\[^\\]+\\/i, "~\\");
}

function normalizePathKey(p: string): string {
  return p.trim().toLowerCase().replace(/\//g, "\\");
}

export function TunePickerModal({
  open,
  isStartupPrompt,
  terxList,
  activeTunePath,
  recentPaths,
  promptOnStartup,
  onTogglePromptOnStartup,
  onSelectPath,
  onUploadFile,
  onRefreshList,
  onOpenStartupBuilder,
  onClose,
}: TunePickerModalProps) {
  const [query, setQuery] = useState("");
  const [busyPath, setBusyPath] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setErrorMsg(null);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busyPath) {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, busyPath, onClose]);

  const recentIndexMap = useMemo(() => {
    const map = new Map<string, number>();
    recentPaths.forEach((p, idx) => map.set(normalizePathKey(p), idx));
    return map;
  }, [recentPaths]);

  const activeKey = activeTunePath ? normalizePathKey(activeTunePath) : null;

  const filteredList = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = terxList.filter((cal) => {
      if (!q) return true;
      return (
        cal.filename.toLowerCase().includes(q) ||
        (cal.folder || cal.path).toLowerCase().includes(q) ||
        (cal.tune_comment || "").toLowerCase().includes(q)
      );
    });
    return [...list].sort((a, b) => {
      const aKey = normalizePathKey(a.path);
      const bKey = normalizePathKey(b.path);
      const aRecent = recentIndexMap.has(aKey) ? recentIndexMap.get(aKey)! : 999;
      const bRecent = recentIndexMap.has(bKey) ? recentIndexMap.get(bKey)! : 999;
      if (aRecent !== bRecent) return aRecent - bRecent;
      return (b.mtime || 0) - (a.mtime || 0);
    });
  }, [terxList, query, recentIndexMap]);

  if (!open) return null;

  const handleOpenPath = async (path: string) => {
    setErrorMsg(null);
    setBusyPath(path);
    try {
      await onSelectPath(path);
      onClose();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyPath(null);
    }
  };

  const handleUpload = async (file: File) => {
    if (!file.name.toLowerCase().endsWith(".terx")) {
      setErrorMsg("Please select a Holley Terminator X (.terx) calibration file.");
      return;
    }
    setErrorMsg(null);
    setBusyPath(file.name);
    try {
      await onUploadFile(file);
      onClose();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyPath(null);
    }
  };

  const handleBrowse = async () => {
    setErrorMsg(null);
    const nativeBrowse = window.pywebview?.api?.browse_terx;
    if (nativeBrowse) {
      setBusyPath("__browse__");
      try {
        const res = await nativeBrowse();
        if (res?.status === "selected" && res.path) {
          await onSelectPath(res.path);
          onClose();
        } else if (res?.status === "error") {
          setErrorMsg(res.message || "Could not open selected calibration file.");
        }
      } catch {
        // Fallback to standard browser file chooser if native bridge is unavailable
        fileInputRef.current?.click();
      } finally {
        setBusyPath(null);
      }
      return;
    }
    fileInputRef.current?.click();
  };

  const handleRefresh = async () => {
    setScanning(true);
    setErrorMsg(null);
    try {
      await onRefreshList();
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="cell-modal tune-picker-modal" role="dialog" aria-modal="true" aria-label="Open Terminator X Tune">
      <div className="cell-modal-backdrop" onClick={() => !busyPath && onClose()} />
      <div className="cell-modal-content tune-picker-content">
        <div className="cell-modal-header tune-picker-header">
          <div className="cell-modal-title-group">
            <span className="modal-icon">📂</span>
            <div>
              <h3>Open Terminator X Tune (.terx)</h3>
              <p className="tune-picker-subtitle">
                {isStartupPrompt
                  ? "Choose the calibration you want to work on to load its 16×16 Base VE & Spark tables."
                  : "Switch active base calibration or browse for another .terx file on your computer."}
              </p>
            </div>
          </div>
          <button
            type="button"
            className="modal-close-btn"
            disabled={Boolean(busyPath)}
            onClick={onClose}
            aria-label="Close tune picker"
          >
            &times;
          </button>
        </div>

        <div className="tune-picker-body">
          {/* Primary Browse + Drag & Drop Zone */}
          <div
            className={`tune-drop-zone ${dragOver ? "drag-over" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragOver(false);
              const f = e.dataTransfer.files?.[0];
              if (f) handleUpload(f);
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".terx"
              style={{ display: "none" }}
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleUpload(f);
                e.target.value = "";
              }}
            />
            <div className="tune-drop-actions">
              <button
                type="button"
                className="header-btn cta-btn tune-browse-btn"
                disabled={Boolean(busyPath)}
                onClick={handleBrowse}
              >
                {busyPath === "__browse__" ? "⏳ Opening File Browser..." : "📂 Browse Computer for .terx File..."}
              </button>
              <button
                type="button"
                className="header-btn secondary-btn"
                disabled={scanning || Boolean(busyPath)}
                onClick={handleRefresh}
                title="Rescan Documents\Holley, Desktop, and configured folders for .terx tunes"
              >
                {scanning ? "⏳ Scanning..." : "🔄 Rescan Folders"}
              </button>
            </div>
            <span className="tune-drop-hint">
              Or drag &amp; drop any <code>.terx</code> file here
            </span>
          </div>

          {errorMsg && (
            <div className="tune-picker-error" role="alert">
              ⚠️ {errorMsg}
            </div>
          )}

          {/* Discovered Local Tunes */}
          <div className="tune-list-section">
            <div className="tune-list-toolbar">
              <span className="tune-list-heading">
                DISCOVERED TUNES ({filteredList.length}
                {terxList.length !== filteredList.length ? ` of ${terxList.length}` : ""})
              </span>
              {terxList.length > 0 && (
                <input
                  type="text"
                  className="tune-search-input"
                  placeholder="Filter by filename, folder, or note..."
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              )}
            </div>

            <div className="tune-picker-list">
              {filteredList.length === 0 ? (
                <div className="tune-empty-state">
                  {terxList.length === 0 ? (
                    <>
                      <strong>No .terx files found in standard Holley folders yet.</strong>
                      <span>
                        Click <strong>Browse Computer for .terx File...</strong> above to select your tune from anywhere
                        on your PC or USB drive.
                      </span>
                    </>
                  ) : (
                    <span>No tunes match &ldquo;{query}&rdquo;.</span>
                  )}
                </div>
              ) : (
                filteredList.map((cal) => {
                  const key = normalizePathKey(cal.path);
                  const isActive = activeKey !== null && key === activeKey;
                  const isLastUsed = recentIndexMap.get(key) === 0 && !isActive;
                  const isLoading = busyPath === cal.path;

                  return (
                    <button
                      key={cal.path}
                      type="button"
                      className={`tune-card ${isActive ? "active" : ""}`}
                      disabled={Boolean(busyPath)}
                      onClick={() => handleOpenPath(cal.path)}
                    >
                      <div className="tune-card-main">
                        <div className="tune-card-title-row">
                          <span className="tune-card-name">{cal.filename}</span>
                          {isActive && <span className="tune-pill active">ACTIVE</span>}
                          {isLastUsed && <span className="tune-pill recent">★ LAST USED</span>}
                          {cal.checksum_verified ? (
                            <span className="tune-pill ok" title={`CRC-32 ${cal.crc || ""}`}>
                              ✓ CRC OK
                            </span>
                          ) : (
                            <span className="tune-pill warn">UNVERIFIED</span>
                          )}
                        </div>
                        <div className="tune-card-meta">
                          <span className="tune-card-folder" title={cal.path}>
                            📁 {compactFolder(cal.folder, cal.path)}
                          </span>
                          <span className="tune-card-date">
                            {formatModified(cal.mtime)}
                            {cal.filesize_bytes ? ` • ${formatFileSize(cal.filesize_bytes)}` : ""}
                          </span>
                        </div>
                        {cal.tune_comment && (
                          <div className="tune-card-comment">&ldquo;{cal.tune_comment}&rdquo;</div>
                        )}
                      </div>
                      <span className="tune-card-cta">{isLoading ? "Loading..." : "Open →"}</span>
                    </button>
                  );
                })
              )}
            </div>
          </div>
        </div>

        <div className="cell-modal-footer tune-picker-footer">
          <label className="toggle-control compact-toggle tune-startup-toggle">
            <input
              type="checkbox"
              checked={promptOnStartup}
              onChange={(e) => onTogglePromptOnStartup(e.target.checked)}
            />
            <span>Prompt to open a tune on startup</span>
          </label>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {onOpenStartupBuilder && (
              <button
                type="button"
                className="header-btn secondary-btn open-tune-highlight"
                disabled={Boolean(busyPath)}
                onClick={() => {
                  onClose();
                  onOpenStartupBuilder();
                }}
                title="Starting a brand-new build? Generate a safe first-fire base tune from your engine specs"
              >
                🛠️ New Build? Startup Tune
              </button>
            )}
            <button
              type="button"
              className="header-btn secondary-btn"
              disabled={Boolean(busyPath)}
              onClick={onClose}
            >
              {isStartupPrompt ? "Skip (Use Default Base VE)" : "Cancel"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
