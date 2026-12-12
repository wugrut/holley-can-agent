"""
factory.py — Canonical CAN hardware adapter factory and channel defaults.

Single source of truth for resolving default channel names and instantiating
Holley WinUSB, Virtual Simulator, SocketCAN, or python-can USB adapters across
CLI entry points, CANListener, and REST routes.
"""

from __future__ import annotations

import logging
from typing import Optional

from app.hardware.interface import HardwareInterface

logger = logging.getLogger("efi.hardware.factory")


def default_channel_for_interface(interface: str) -> str:
    """Return the canonical default channel name for a given CAN interface."""
    iface = (interface or "").lower()
    if iface in ("holley", "holley_usbcan"):
        return "HOLLEY_USBCAN_0"
    if iface in ("simulator", "virtual"):
        return "multi_cycle"
    if iface == "pcan":
        return "PCAN_USBBUS1"
    return "can0"


def create_hardware_adapter(
    interface: str,
    channel: Optional[str] = None,
    bitrate: int = 1_000_000,
    scenario_name: Optional[str] = None,
    broadcast_hz: float = 20.0,
) -> HardwareInterface:
    """
    Instantiate the appropriate HardwareInterface adapter for the requested transport.
    """
    iface = (interface or "holley").lower()
    resolved_channel = channel or default_channel_for_interface(iface)

    if iface in ("simulator", "virtual"):
        from app.hardware.simulator import SimulationScenario, VirtualSimulatorAdapter

        raw_scenario = scenario_name or resolved_channel
        try:
            scenario = SimulationScenario(raw_scenario)
        except ValueError:
            logger.warning("Unknown scenario '%s', defaulting to multi_cycle", raw_scenario)
            scenario = SimulationScenario.MULTI_CYCLE
        return VirtualSimulatorAdapter(scenario=scenario, broadcast_hz=broadcast_hz)

    if iface in ("holley", "holley_usbcan"):
        from app.hardware.holley_usbcan import HolleyUsbCanAdapter

        return HolleyUsbCanAdapter(channel=resolved_channel, bitrate=bitrate)

    if iface == "socketcan":
        from app.hardware.socketcan import SocketCanAdapter

        return SocketCanAdapter(channel=resolved_channel, bitrate=bitrate)

    from app.hardware.usb_can import UsbCanAdapter

    return UsbCanAdapter(interface=iface, channel=resolved_channel, bitrate=bitrate)
