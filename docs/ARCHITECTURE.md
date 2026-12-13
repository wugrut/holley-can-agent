# System Architecture — EFI Intelligence Copilot

**System:** Holley EFI Intelligence Copilot  
**Version:** 3.0.0  
**Architecture Style:** Layered, Event-Driven, Grounded Agentic AI Architecture (FastAPI + React/TypeScript + Native WebView2 Shell)  
**Primary Target:** Holley Terminator X & Terminator X MAX (Generalized Multi-Build Core)

---

## 1. Architectural Philosophy

Holley EFI Intelligence Copilot separates low-level binary transport/file ingestion, deterministic physics and VE optimization, grounded agent tools, and AI reasoning into strict, non-leaky tiers:

```text
[ INGESTION & DATA SOURCES ]
   ├── Binary Holley Datalogs (.dl / .dlz — V3 2512-byte & V6 4120-byte headers, NumPy + LRU cache)
   ├── Holley Terminator X Calibrations (.terx — Fuel 0x00A7 + Spark 0x00A1 + IEEE CRC-32)
   ├── Real-Time CAN 2.0B Frames (1 Mbit/s Native WinUSB / PCAN / SLCAN / Virtual Simulator)
   └── Zero-Touch AutoHandoffWatcher (automatic WinUSB yield/reclaim + 1.5s Holley folder watch)
   │
   ▼
[ DETERMINISTIC PROCESSING, PHYSICS & OPTIMIZATION TIER ]
   ├── HolleyDatalogParser (NumPy-accelerated .dl/.dlz decompression & multi-channel extraction)
   ├── VETableOptimizer (4-cell bilinear attribution, |dTPS/dt| <= 25%/s, ECT >= 160°F, IAT <= 165°F,
   │                     -3.0 PSI rail-sag interlock, Learn folding, add-only boost safety extrapolation)
   ├── StartupBaseTuneBuilder (offline first-fire 16x16 Base VE/Spark/AFR physics, IDC% & MAP preflight,
   │                           cold-start/idle/4L60E/4L80E schedules, bilinear .terx patcher)
   └── PostPullDetector & AlertEngine (WOT slicing, 1:1 rail differential, Bank 1/2 imbalance, knock advice)
   │
   ▼
[ GROUNDED TOOL EXECUTION TIER ]
   ├── get_vehicle_specs()            (Active config.yaml build profile)
   ├── audit_fuel_system()            (1:1 boost-referenced rail differential & injector safety)
   ├── get_ve_recommendations()       (16x16 VE matrix, sample counts, rich/lean & boost-extrapolated cells)
   ├── analyze_datalog()              (WOT pulls, boost ramps, wideband tracking, knock retard)
   └── list_available_datalogs()      (Discovered local & synced Holley datalogs)
   │
   ▼
[ AGENTIC AI REASONING TIER (google-genai SDK + DPAPI Key Store) ]
   ├── Google Gemini 4 (Hydrogen / Neon / Carbon) & 3.8 Flash (45s timeout + fallback chain)
   ├── Offline Deterministic Fallback Engine (explicit fallback badge when API key/network absent)
   └── Conversational Calibration Co-Driver
   │
   ▼
[ THREE-WORKSPACE NATIVE DESKTOP & WEB UI (Vite + React 19 + TypeScript + pywebview) ]
   ├── Startup Open-Tune (.terx) Prompt Modal (discovered tunes + native Win32 file picker + drag/drop)
   ├── ⚡ Live Dash      — Customizable digital HUD, 4 presets, circuit fault badges, pre-pass checklist
   ├── 🎯 Tuning Studio  — Markdown Gemini 4 chat + Terminator X V3 Rainbow 16x16 VE / Spark & Knock grid
   └── 🛠️ Startup Tune   — New-build safe first-fire generator, IDC preflight, Studio loader & .terx patcher
```

---

## 2. Directory & Package Structure

```text
holley-can-agent/
├── portable_entry.py               # PyInstaller console-free entrypoint routing to Desktop/Web or CLI
├── build_portable.py               # PyInstaller (--noconsole) + Portable ZIP + Google Drive sync builder
├── config.yaml                     # Generic Holley Terminator X / X MAX default configuration
├── config.fairmont.example.yaml    # Example custom build profile (1980 Ford Fairmont Turbo 4.8L LS)
├── requirements.txt                # Python dependencies (fastapi, uvicorn, google-genai, pywebview, etc.)
│
├── holley_can/                     # Core Python Backend Package
│   ├── bootstrap.py                # Canonical FastAPI + CANListener + Storage + AlertEngine assembly
│   ├── desktop.py                  # pywebview Edge WebView2 shell + STA Win32 .terx file picker bridge
│   ├── agent_api.py                # FastAPI app factory, WebSocket broadcaster, optional LAN token guard
│   ├── schemas.py                  # Typed Pydantic REST API request/response contracts
│   ├── key_store.py                # Windows DPAPI server-side encrypted Gemini API key persistence
│   ├── security.py                 # Path allow-listing and upload filename sanitization
│   ├── dl_parser.py                # NumPy-vectorized Holley .dl/.dlz binary decompressor & LRU cache
│   ├── terx_parser.py              # Reverse-engineered .terx parser/writer (Fuel 0x00A7, Spark 0x00A1, CRC-32)
│   ├── gemini_agent.py             # Google Gemini 4 client, tool dispatch, 45s timeout & fallback chain
│   ├── agent_tools.py              # Grounded deterministic tool implementations for Gemini
│   ├── copilot_service.py          # Offline deterministic calibration rule engine
│   ├── listener.py                 # Real-time CAN 2.0B listener & frame routing
│   ├── protocol.py                 # 29-bit HEFI/Racepak arbitration decoding & circuit fault bitfields
│   ├── alerts.py                   # Live safety alert engine
│   ├── storage.py                  # Async SQLite WAL time-series & alert persistence
│   ├── tuning/
│   │   ├── ve_optimizer.py         # 16x16 bilinear VE optimizer, autosave, revisions & startup baseline loader
│   │   ├── startup_builder.py      # Offline physics Startup Tune generator, resampler & printable HTML guide
│   │   ├── post_pull.py            # WOT scorecard, pull-to-pull comparison & Bank 1/2 imbalance checks
│   │   ├── vehicle_physics.py      # Fuel rail delta, converter slip, transport delay & spec normalization
│   │   └── watcher.py              # AutoHandoffWatcher (automatic WinUSB yield/reclaim + datalog watch)
│   ├── routes/
│   │   ├── telemetry.py            # /, /api/health, live channels, diagnostics, no-store cache headers
│   │   ├── hardware.py             # Adapter discovery, status, reconnect & diagnostic log export
│   │   ├── optimizer.py            # 16x16 VE matrix, reset, revisions, autosave & HTML session report
│   │   ├── terx.py                 # .terx discover (with folder metadata), load, upload, export & download
│   │   ├── startup.py              # Startup Tune presets, generate, apply_studio, patch_terx & export_guide
│   │   ├── copilot.py              # Gemini 4 ask, DPAPI key update, model switch, chat reset & status
│   │   ├── session_log.py          # Datalog upload, listing & historical session endpoints
│   │   └── websocket.py            # /ws live telemetry, alerts & auto-pull/auto-tune broadcast
│   └── static/                     # Compiled production frontend bundle (built from frontend/)
│
├── frontend/                       # Vite + React 19 + TypeScript UI
│   └── src/
│       ├── App.tsx                 # Top-level state, WebSocket wiring, 3-tab router & startup prompt flow
│       ├── components/
│       │   ├── Header.tsx          # 3-tab nav, clickable CAN Connection Manager drawer, DPAPI AI key drawer
│       │   ├── TunePickerModal.tsx # Startup & switcher .terx picker (Win32 browse, drag/drop, search, recent)
│       │   ├── StartupTunePanel.tsx# New-build Startup Tune tab (presets, form, IDC audit, rainbow tables)
│       │   ├── VeOptimizerPanel.tsx# Terminator X V3 Rainbow 16x16 VE/Spark grid, live tracer, drag-select
│       │   ├── CopilotPanel.tsx    # Gemini 4 chat with MarkdownBody, auto-scroll & quick tuner prompts
│       │   ├── MarkdownBody.tsx    # XSS-safe Markdown renderer for AI calibration responses
│       │   ├── LiveDash.tsx        # Full-screen digital gauge HUD + presets + circuit faults
│       │   ├── WotPullChart.tsx    # Multi-trace WOT pull telemetry canvas
│       │   └── CellDetailModal.tsx # Detailed single-cell inspector & Gemini handoff
│       ├── hooks/useTelemetrySocket.ts
│       ├── services/api.ts
│       └── styles/app.css          # Matte carbon / gunmetal + Holley crimson + Terminator X rainbow styles
│
├── app/hardware/                   # Hardware transport factory, WinUSB cable driver & detection utilities
└── tests/                          # Automated Test Suite (163 tests passing)
```

---

## 3. Core Component Architectures

### 3.1 Native Desktop Shell & Win32 File Picker (`holley_can/desktop.py`)
- Launches Uvicorn on a daemon thread, polls `/api/health`, opens a dark-themed `pywebview` Edge WebView2 window (`--noconsole` / `runw.exe`), and sets `server.should_exit = True` on window close so no background processes or WinUSB locks linger.
- Exposes `DesktopJsApi.browse_terx()` to JavaScript (`window.pywebview.api.browse_terx()`), running `comdlg32.GetOpenFileNameW` on a dedicated STA-initialized thread starting in the user's Holley folder. Explicitly user-selected folders are authorized in `app.state.extra_allowed_dirs` so saving `<tune>_copilot_vN.terx` writes right alongside the original tune.

### 3.2 16×16 VE Optimizer (`holley_can/tuning/ve_optimizer.py`)
- Uses **4-cell bilinear attribution** matching Holley Terminator X ECU interpolation across adjacent MAP and RPM breakpoints.
- Rejects transients ($|d\text{TPS}/dt| > 25\%/\text{s}$, $|d\text{MAP}/dt| > 65\text{ kPa/s}$), cold coolant ($\text{ECT} < 160^\circ\text{F}$), heat-soaked MAT ($\text{IAT} > 165^\circ\text{F}$), DFCO, and staging intervals.
- Enforces `-3.0 PSI` fuel-pressure differential sag interlock (never recommends adding VE when rail pressure drops), caps per-pass cell moves at `±5%`, supports opt-in **Add-Only Boost Safety Extrapolation** (`>105 kPa`), thread-safe locking (`RLock`), revision snapshots, and `./data/ve_session_autosave.json` session persistence.

### 3.3 Physics-Based Startup Tune Generator (`holley_can/tuning/startup_builder.py`)
- Computes tailored 16-point MAP & RPM axes, conservative safe-rich (`+6–8%`) **16×16 Base Fuel VE**, conservative **16×16 Base Spark Timing** (with cam-adjusted idle advance, cruise vacuum advance, and fuel/intercooler-scaled boost retard), and **16×16 Target AFR** tables purely offline.
- Runs preflight hardware sizing math (estimated FWHP, pressure-corrected injector flow, estimated peak IDC%, and MAP sensor headroom) and generates cold-start/cranking/IAC schedules, 4L60E/4L80E shift baselines, and Terminator X V3 Wizard checklists.
- Supports direct Studio loading (`load_startup_baseline`), bilinear resampling onto an existing `.terx` file's axes (`update_ve_table` + `update_spark_table` with CRC-32 recalculation), and standalone HTML guide export.

### 3.4 Automatic WinUSB Handoff (`holley_can/tuning/watcher.py`)
- Monitors `Terminator X.exe` process locks: cleanly stops live Holley WinUSB streaming when Terminator X opens and automatically reclaims the cable after it closes.
- Watches `Documents\Holley\Terminator X V3\Data Logs\`, OneDrive, configured `watch_dirs`, and removable SD cards every `1.5 s` using `asyncio.to_thread` so disk I/O never stalls telemetry broadcasts.

---

## 4. Hardware Transport Abstraction

| Adapter | Backend Driver | Protocol | Status |
|:---|:---|:---|:---|
| **Holley 558-443 USB-CAN** | Native WinUSB (`app/hardware/`) | HEFI 29-bit CAN 2.0B + Read-Only RPC | `VERIFIED` |
| **PEAK PCAN-USB** | `python-can` (`pcan`) | 29-bit CAN 2.0B @ 1 Mbps | `VERIFIED` |
| **CANable / CANable Pro** | `python-can` (`slcan`) | 29-bit CAN 2.0B @ 1 Mbps | `VERIFIED` |
| **Virtual Simulator** | Pure Python generator | Multi-cycle telemetry profiles | `VERIFIED` |

---

## 5. Security & Safety Firewalls

1. **Read-Only ECU Safety Invariant:** Under no circumstances does the application issue ECU flash commands or write packets over CAN. All `.terx` exports/patches write brand-new versioned local files (`*_copilot_vN.terx` / `*_startup_vN.terx`) with verified IEEE 802.3 CRC-32 checksums.
2. **Server-Side DPAPI Key Storage (`holley_can/key_store.py`):** Gemini API keys are encrypted per-user with Windows DPAPI on disk and never stored in browser `localStorage` (legacy browser keys are migrated and purged automatically on startup).
3. **Loopback Default & Optional LAN Guard:** FastAPI binds to `127.0.0.1:8420` by default; optional `api.lan_token` / `HOLLEY_API_TOKEN` enforces `X-API-Token` authentication on non-loopback mutating requests.
4. **Path Allow-Listing (`holley_can/security.py`):** Local `.terx`/datalog endpoints validate extensions and enforce permitted root folders (plus folders explicitly chosen by the local user via the Win32 desktop file picker).
