"""
main.py — Headless service entry point for the Holley CAN Agent.

Thin wrapper delegating runtime assembly to holley_can.bootstrap.build_dashboard_runtime
and config loading to portable_entry.load_config. Intended for systemd/headless hosts
(e.g. GMKtec EVO-X2 on Linux SocketCAN).
"""

from __future__ import annotations

import asyncio
import logging

import uvicorn

from holley_can.bootstrap import build_dashboard_runtime
from portable_entry import load_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-8s │ %(name)-24s │ %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("holley-can-agent")


async def main(config_path: str = "config.yaml") -> None:
    config = load_config(config_path)
    can_cfg = config.get("can", {})
    api_cfg = config.get("api", {})

    logger.info("═══════════════════════════════════════════════════")
    logger.info("  Holley CAN Agent — Terminator X Max Interface")
    logger.info("═══════════════════════════════════════════════════")

    runtime = build_dashboard_runtime(
        interface=can_cfg.get("interface", "socketcan"),
        channel=can_cfg.get("channel", "can0"),
        bitrate=can_cfg.get("bitrate", 1_000_000),
        config_dict=config,
        receive_own_messages=can_cfg.get("receive_own_messages", False),
    )

    async def periodic_tasks() -> None:
        cleanup_counter = 0
        while True:
            await asyncio.sleep(1.0)
            await runtime.alert_engine.check_dropouts()
            cleanup_counter += 1
            if cleanup_counter >= 3600:
                cleanup_counter = 0
                await runtime.storage.cleanup_old_data()

    periodic_task = asyncio.create_task(periodic_tasks())

    server = uvicorn.Server(
        uvicorn.Config(
            runtime.app,
            host=api_cfg.get("host", "0.0.0.0"),
            port=api_cfg.get("port", 8420),
            log_level="info",
        )
    )
    try:
        await server.serve()
    finally:
        periodic_task.cancel()
        try:
            await periodic_task
        except asyncio.CancelledError:
            pass


if __name__ == "__main__":
    asyncio.run(main())
