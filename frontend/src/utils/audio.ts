const MUTE_KEY = "holley_audio_muted_v1";
const TTS_KEY = "holley_tts_enabled_v1";

export function isAudioMuted(): boolean {
  return localStorage.getItem(MUTE_KEY) === "1";
}

export function setAudioMuted(muted: boolean): void {
  localStorage.setItem(MUTE_KEY, muted ? "1" : "0");
}

export function isTtsEnabled(): boolean {
  return localStorage.getItem(TTS_KEY) !== "0";
}

export function setTtsEnabled(enabled: boolean): void {
  localStorage.setItem(TTS_KEY, enabled ? "1" : "0");
}

let sharedAudioCtx: AudioContext | null = null;

function getAudioContext(): AudioContext | null {
  try {
    const Ctor =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Ctor) return null;
    if (!sharedAudioCtx) sharedAudioCtx = new Ctor();
    if (sharedAudioCtx.state === "suspended") {
      sharedAudioCtx.resume().catch(() => {});
    }
    return sharedAudioCtx;
  } catch {
    return null;
  }
}

export function playAlertChime(severity: "info" | "warning" | "critical" = "info"): void {
  if (isAudioMuted()) return;
  const ctx = getAudioContext();
  if (!ctx) return;

  const now = ctx.currentTime;
  const freqs =
    severity === "critical"
      ? [880, 660, 880]
      : severity === "warning"
      ? [660, 880]
      : [523.25, 659.25];

  freqs.forEach((freq, idx) => {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = severity === "critical" ? "sawtooth" : "sine";
    osc.frequency.setValueAtTime(freq, now + idx * 0.12);
    gain.gain.setValueAtTime(0.001, now + idx * 0.12);
    gain.gain.exponentialRampToValueAtTime(0.14, now + idx * 0.12 + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.001, now + idx * 0.12 + 0.11);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now + idx * 0.12);
    osc.stop(now + idx * 0.12 + 0.12);
  });
}

export function speakAnnouncement(text: string): void {
  if (isAudioMuted() || !isTtsEnabled()) return;
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  try {
    const cleaned = text.replace(/[#*`_]/g, "").trim().slice(0, 240);
    if (!cleaned) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(cleaned);
    utter.rate = 1.05;
    window.speechSynthesis.speak(utter);
  } catch {
    // Ignore speech synthesis failures on headless/unsupported hosts
  }
}
