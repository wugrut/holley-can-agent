"""
copilot_main.py — CLI wrapper for headless EFI Intelligence Copilot sessions.

Delegates directly to portable_entry.run_copilot_session so session recording,
baseline learning, event detection, and report generation share one code path.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from portable_entry import run_copilot_session

if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


async def run_copilot(
    use_simulator: bool = False,
    scenario_name: str = "multi_cycle",
    duration_s: float = 10.0,
    db_path: str = "./data/copilot_sessions.db",
    vehicle_name: str = "Holley Terminator X MAX Vehicle",
    interface: str = "holley",
    channel: str = "HOLLEY_USBCAN_0",
    bitrate: int = 1_000_000,
    out_dir: str = "./data",
) -> None:
    """Orchestrates an EFI Intelligence Copilot recording and analytical run."""
    target_interface = "simulator" if use_simulator else interface
    await run_copilot_session(
        interface=target_interface,
        channel=channel,
        bitrate=bitrate,
        scenario_name=scenario_name,
        duration_s=duration_s,
        db_path=db_path,
        out_dir=out_dir,
        vehicle_name=vehicle_name,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="EFI Intelligence Copilot")
    parser.add_argument("--simulator", action="store_true", default=False, help="Use virtual simulator")
    parser.add_argument("--interface", type=str, default="holley", help="CAN interface (holley, pcan, slcan, socketcan)")
    parser.add_argument("--channel", type=str, default="HOLLEY_USBCAN_0", help="CAN channel")
    parser.add_argument("--bitrate", type=int, default=1_000_000, help="Bitrate in bps")
    parser.add_argument("--scenario", type=str, default="wot_pull_lean_dev", help="Simulator scenario name")
    parser.add_argument("--duration", type=float, default=6.0, help="Run duration in seconds")
    parser.add_argument("--db", type=str, default="./data/copilot_sessions.db", help="SQLite database path")
    args = parser.parse_args()

    asyncio.run(
        run_copilot(
            use_simulator=args.simulator,
            scenario_name=args.scenario,
            duration_s=args.duration,
            db_path=args.db,
            interface=args.interface,
            channel=args.channel,
            bitrate=args.bitrate,
        )
    )


if __name__ == "__main__":
    main()
