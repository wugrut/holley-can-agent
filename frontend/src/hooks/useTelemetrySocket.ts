import { useEffect, useRef, useState } from "react";
import type { LiveAlert, LiveChannel, WsAutoPullEvent, WsAutoTuneEvent } from "../types/api";

interface TelemetrySocketOptions {
  onAutoPull?: (event: WsAutoPullEvent) => void;
  onAutoTune?: (event: WsAutoTuneEvent) => void;
  onLiveAlerts?: (alerts: LiveAlert[]) => void;
}

const MAX_SPARKLINE_POINTS = 60;

export function useTelemetrySocket(options: TelemetrySocketOptions = {}) {
  const [channels, setChannels] = useState<Record<string, LiveChannel>>({});
  const [connected, setConnected] = useState(false);
  const [fps, setFps] = useState(0);
  const historyRef = useRef<Record<string, number[]>>({});
  const pendingRef = useRef<Record<string, LiveChannel>>({});
  const rafIdRef = useRef<number | null>(null);
  const frameCountRef = useRef(0);
  const optionsRef = useRef(options);
  optionsRef.current = options;

  useEffect(() => {
    const fpsTimer = window.setInterval(() => {
      setFps(frameCountRef.current);
      frameCountRef.current = 0;
    }, 1000);

    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let disposed = false;

    const scheduleFlush = () => {
      if (rafIdRef.current !== null || disposed) return;
      rafIdRef.current = window.requestAnimationFrame(() => {
        rafIdRef.current = null;
        if (disposed) return;
        const batch = pendingRef.current;
        if (Object.keys(batch).length > 0) {
          pendingRef.current = {};
          setChannels((prev) => ({ ...prev, ...batch }));
        }
      });
    };

    const connect = () => {
      if (disposed) return;
      const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      ws = new WebSocket(`${protocol}//${window.location.host}/ws`);

      ws.onopen = () => {
        if (!disposed) setConnected(true);
      };

      ws.onclose = () => {
        if (!disposed) {
          setConnected(false);
          reconnectTimer = window.setTimeout(connect, 2000);
        }
      };

      ws.onerror = () => {
        ws?.close();
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "init" || msg.type === "update" || msg.type === "snapshot") {
            const incoming = (msg.channels || {}) as Record<string, LiveChannel>;
            const keys = Object.keys(incoming);
            if (keys.length > 0) {
              frameCountRef.current += keys.length;
              for (const key of keys) {
                const val = incoming[key]?.value;
                if (typeof val === "number" && Number.isFinite(val)) {
                  const arr = historyRef.current[key] || [];
                  arr.push(val);
                  if (arr.length > MAX_SPARKLINE_POINTS) arr.shift();
                  historyRef.current[key] = arr;
                }
                pendingRef.current[key] = incoming[key];
              }
              scheduleFlush();
            }
            const rawAlerts = msg.alerts;
            if (Array.isArray(rawAlerts) && rawAlerts.length > 0) {
              const normalized: LiveAlert[] = rawAlerts.map((a: Record<string, unknown>, i: number) => ({
                id: `${Date.now()}_${i}_${String(a.alert_type || "alert")}`,
                alert_type: String(a.alert_type || "alert"),
                severity: (a.severity === "critical" || a.severity === "warning" ? a.severity : "info") as LiveAlert["severity"],
                channel: a.channel ? String(a.channel) : undefined,
                message: String(a.message || ""),
                value: typeof a.value === "number" ? a.value : undefined,
                threshold: typeof a.threshold === "number" ? a.threshold : undefined,
                timestamp: typeof a.timestamp === "number" ? a.timestamp : Date.now() / 1000,
                active: Boolean(a.active ?? true),
              }));
              optionsRef.current.onLiveAlerts?.(normalized);
            }
          } else if (msg.type === "auto_pull_analyzed") {
            optionsRef.current.onAutoPull?.(msg as WsAutoPullEvent);
          } else if (msg.type === "auto_tune_detected") {
            optionsRef.current.onAutoTune?.(msg as WsAutoTuneEvent);
          }
        } catch {
          // Ignore malformed frames
        }
      };
    };

    connect();

    return () => {
      disposed = true;
      window.clearInterval(fpsTimer);
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (rafIdRef.current !== null) window.cancelAnimationFrame(rafIdRef.current);
      ws?.close();
    };
  }, []);

  return {
    channels,
    connected,
    fps,
    historyRef,
  };
}
