"""
watcher.py — Zero-touch AutoHandoffWatcher for Holley datalog & tune file monitoring.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, Optional

from ..dl_parser import HolleyDatalogParser, discover_local_holley_files
from .post_pull import PostPullDetector
from .ve_optimizer import VETableOptimizer

logger = logging.getLogger(__name__)


class AutoHandoffWatcher:
    """
    Zero-touch background coordinator that:
      1. Monitors Terminator X.exe WinUSB lock state (yielding or reclaiming the cable).
      2. Watches Documents/Holley/Terminator X V3/Data Logs for new or updated .dl/.dlz files,
         auto-ingesting them into the 16x16 VE Optimizer and Post-Pull Scorecard engine.
    """

    def __init__(
        self,
        listener: Any,
        ve_optimizer: VETableOptimizer,
        pull_detector: PostPullDetector,
        on_event_callback: Optional[Callable[[Dict[str, Any]], Coroutine]] = None,
        preload_latest: bool = False,
    ):
        self.listener = listener
        self.ve_optimizer = ve_optimizer
        self.pull_detector = pull_detector
        self.on_event_callback = on_event_callback
        self.preload_latest = preload_latest
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._seen_mtimes: Dict[str, float] = {}
        self._last_stat: Dict[str, tuple] = {}
        self._fail_counts: Dict[str, int] = {}
        self.max_ingest_retries = 3
        self.handoff_mode: str = "initializing"
        self.last_auto_ingested_log: Optional[str] = None
        self._last_reclaim_attempt: float = 0.0
        self._reclaim_cooldown_s: float = 5.0

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        files = await asyncio.to_thread(discover_local_holley_files)
        for dl in files.get("datalogs", []):
            self._seen_mtimes[dl["path"]] = dl["modified"]
        for tune in files.get("tunes", []):
            self._seen_mtimes[tune["path"]] = tune["modified"]

        if self.preload_latest and files.get("datalogs") and self.ve_optimizer.total_samples_ingested == 0:
            latest = files["datalogs"][0]
            try:
                await asyncio.to_thread(self._ingest_file, latest["path"])
            except Exception as e:
                logger.debug("Initial datalog preload skipped: %s", e)

        self._task = asyncio.create_task(self._watch_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    def _ingest_file(self, path: str) -> Dict[str, Any]:
        parser = HolleyDatalogParser(path)
        rows = parser.parse_rows()
        self.ve_optimizer.ingest_datalog(path)

        wot_rows = [r for r in rows if r.get("tps", 0.0) >= 75.0]
        scorecard = None
        if wot_rows:
            dur = wot_rows[-1].get("timestamp_s", 0.0) - wot_rows[0].get("timestamp_s", 0.0)
            scorecard = self.pull_detector.build_scorecard(wot_rows, duration_s=max(1.0, dur))
            scorecard["log_name"] = Path(path).name
            self.pull_detector.recent_scorecards[:] = [
                s for s in self.pull_detector.recent_scorecards if s.get("log_name") != scorecard["log_name"]
            ]
            self.pull_detector.recent_scorecards.insert(0, scorecard)
            del self.pull_detector.recent_scorecards[10:]

        self.last_auto_ingested_log = Path(path).name
        return {
            "log_name": Path(path).name,
            "path": path,
            "rows": len(rows),
            "scorecard": scorecard,
        }

    def _is_stable(self, path: str) -> bool:
        """True when the file's size/mtime are unchanged since the previous poll (write finished)."""
        try:
            st = Path(path).stat()
        except OSError:
            return False
        sig = (st.st_size, st.st_mtime)
        stable = self._last_stat.get(path) == sig and st.st_size > 0
        self._last_stat[path] = sig
        return stable

    async def _watch_loop(self) -> None:
        import time

        while self._running:
            try:
                from app.hardware.detection import check_holley_software_lock
                lock_info = await asyncio.to_thread(check_holley_software_lock)
                iface = getattr(self.listener, "interface", "")
                is_holley_usb = iface in ("holley", "holley_usbcan")
                is_running = getattr(self.listener, "_running", False)

                if lock_info.get("locked"):
                    # Yield WinUSB cable cleanly when Terminator X.exe opens
                    if is_holley_usb and is_running and hasattr(self.listener, "stop"):
                        logger.info("Terminator X.exe detected — yielding Holley WinUSB cable.")
                        try:
                            await self.listener.stop()
                        except Exception as e:
                            logger.debug("Yield stop error: %s", e)
                    self.handoff_mode = "watching_holley_datalog_folder (Terminator X.exe active)"
                elif is_running:
                    self.handoff_mode = f"live_can_streaming ({iface or 'can0'})"
                elif is_holley_usb and hasattr(self.listener, "start"):
                    # Automatically reclaim WinUSB cable after Terminator X.exe closes
                    now = time.monotonic()
                    if (now - self._last_reclaim_attempt) >= self._reclaim_cooldown_s:
                        self._last_reclaim_attempt = now
                        try:
                            await self.listener.start()
                            logger.info("Reclaimed Holley WinUSB cable for live CAN streaming.")
                            self.handoff_mode = f"live_can_streaming ({iface})"
                        except Exception:
                            self.handoff_mode = "standby_auto_watch"
                    else:
                        self.handoff_mode = "standby_auto_watch"
                else:
                    self.handoff_mode = "standby_auto_watch"

                files = await asyncio.to_thread(discover_local_holley_files)

                for dl in files.get("datalogs", []):
                    p = dl["path"]
                    mtime = dl["modified"]
                    prev_mtime = self._seen_mtimes.get(p)
                    if prev_mtime is None or mtime > prev_mtime + 0.5:
                        if not self._is_stable(p):
                            continue
                        try:
                            result = await asyncio.to_thread(self._ingest_file, p)
                            frames = await asyncio.to_thread(lambda: HolleyDatalogParser(p).to_decoded_frames())
                        except Exception as e:
                            n = self._fail_counts.get(p, 0) + 1
                            self._fail_counts[p] = n
                            logger.warning("Datalog %s not readable yet (attempt %d): %s", dl["name"], n, e)
                            if n >= self.max_ingest_retries:
                                self._seen_mtimes[p] = mtime
                            continue
                        self._fail_counts.pop(p, None)
                        self._seen_mtimes[p] = mtime
                        logger.info("Auto-ingested Holley datalog: %s", dl["name"])
                        if hasattr(self.listener, "inject_decoded_frames"):
                            await self.listener.inject_decoded_frames(frames)
                        if self.on_event_callback:
                            await self.on_event_callback({
                                "type": "datalog_auto_ingested",
                                **result,
                            })

                for tune in files.get("tunes", []):
                    p = tune["path"]
                    mtime = tune["modified"]
                    prev_mtime = self._seen_mtimes.get(p)
                    if prev_mtime is None or mtime > prev_mtime + 0.5:
                        if not self._is_stable(p):
                            continue
                        self._seen_mtimes[p] = mtime
                        logger.info("Auto-detected Holley tune file: %s", tune["name"])
                        if self.on_event_callback:
                            await self.on_event_callback({
                                "type": "tune_auto_detected",
                                "tune_name": tune["name"],
                                "path": p,
                                "size_bytes": tune.get("size_bytes", 0),
                            })

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug("AutoHandoffWatcher tick error: %s", e)

            await asyncio.sleep(1.5)
