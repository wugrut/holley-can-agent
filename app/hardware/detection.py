"""
Hardware adapter detection and environment discovery.
"""

from __future__ import annotations

import subprocess
import sys
from typing import Any, Dict, List


def check_holley_software_lock() -> Dict[str, Any]:
    """
    Checks if Holley Terminator X.exe / HolleyV6.exe is currently running on Windows.
    Because WinUSB requires exclusive device handle access, Holley tuning software
    must be closed (or offline) before Python can claim the 558-443 USB-to-CAN cable.
    """
    if sys.platform != "win32":
        return {"locked": False, "processes": []}

    locked_procs: List[str] = []
    try:
        out = subprocess.check_output(
            ["tasklist", "/FO", "CSV", "/NH"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for line in out.splitlines():
            lower = line.lower()
            if "terminator x.exe" in lower or "holleyv6.exe" in lower or "holleyefi.exe" in lower:
                parts = [p.strip('"') for p in line.split(",")]
                if parts:
                    locked_procs.append(parts[0])
    except Exception:
        pass

    return {
        "locked": len(locked_procs) > 0,
        "processes": locked_procs,
        "hint": (
            f"Close {', '.join(locked_procs)} (or click Offline) so WinUSB can claim the Holley USB-CAN cable."
            if locked_procs else ""
        ),
    }


def discover_available_adapters() -> List[Dict[str, Any]]:
    """
    Detects potential CAN interfaces available on the host system.
    Returns list of discovered devices and recommended adapter configurations.
    """
    adapters: List[Dict[str, Any]] = []

    # 1. Holley USB-to-CAN communication cable (WinUSB) on Windows [PREFERRED]
    if sys.platform == "win32":
        try:
            from app.hardware.holley_usbcan import enumerate_holley_devices
            holley_paths = enumerate_holley_devices(present_only=True)
            cable_present = len(holley_paths) > 0
            lock_info = check_holley_software_lock()
            lock_suffix = f" [NOTE: {', '.join(lock_info['processes'])} is running]" if lock_info["locked"] else ""
            adapters.append({
                "adapter_type": "holley",
                "name": "Holley USB-CAN Cable (Part 558-443)",
                "channel": "HOLLEY_USBCAN_0",
                "available": True,
                "recommended": True,
                "cable_connected": cable_present,
                "winusb_locked_by_holley_exe": lock_info["locked"],
                "description": (
                    "Official Holley USBCAN Dongle (VID: 0x2AD0, PID: 0x1005 via WinUSB) at 1,000,000 bps [PASSIVE / READ ONLY]"
                    + (" — STATUS: CONNECTED & READY" if cable_present else " — STATUS: CABLE UNPLUGGED")
                    + lock_suffix
                ),
            })
        except Exception:
            pass

    # Check for Linux SocketCAN interfaces
    if sys.platform.startswith("linux"):
        import os
        net_dir = "/sys/class/net"
        if os.path.exists(net_dir):
            for iface in os.listdir(net_dir):
                type_file = os.path.join(net_dir, iface, "type")
                if os.path.exists(type_file):
                    try:
                        with open(type_file, "r") as f:
                            # 280 is ARPHRD_CAN
                            if f.read().strip() == "280":
                                adapters.append({
                                    "adapter_type": "socketcan",
                                    "name": f"Linux SocketCAN ({iface})",
                                    "channel": iface,
                                    "available": True,
                                    "recommended": True,
                                    "description": f"Kernel CAN network interface {iface}",
                                })
                    except Exception:
                        pass

    # Check for serial COM ports on Windows/cross-platform (CANable / SLCAN)
    try:
        import serial.tools.list_ports
        ports = serial.tools.list_ports.comports()
        for p in ports:
            desc = p.description or ""
            lower_desc = desc.lower()
            # Explicitly reject Intel AMT / motherboard management serial ports (e.g. SOL, AMT, LMS)
            if "management" in lower_desc or "amt" in lower_desc or "sol" in lower_desc:
                continue
            is_can_device = any(keyword in lower_desc for keyword in ["canable", "candlelight", "slcan", "can adapter"])
            adapters.append({
                "adapter_type": "slcan",
                "name": f"SLCAN / Serial ({p.device} - {desc})",
                "channel": p.device,
                "available": True,
                "recommended": is_can_device,
                "description": f"Serial-based CAN interface on {p.device} ({desc})",
            })
    except ImportError:
        pass

    # Check for python-can installed backends
    import importlib.util
    try:
        if importlib.util.find_spec("can") is None:
            raise ImportError("python-can not installed")

        # Check for PCAN-USB availability
        pcan_available = False
        if sys.platform == "win32":
            import os
            sys32 = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32", "PCANBasic.dll")
            syswow64 = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "SysWOW64", "PCANBasic.dll")
            if os.path.exists(sys32) or os.path.exists(syswow64):
                pcan_available = True

        adapters.append({
            "adapter_type": "pcan",
            "name": "PEAK PCAN-USB (Channel 1)",
            "channel": "PCAN_USBBUS1",
            "available": True,
            "recommended": pcan_available,
            "description": "PEAK-System PCAN-USB at 1 Mbps listen-only mode" + (" (PCANBasic.dll detected)" if pcan_available else ""),
        })

        adapters.append({
            "adapter_type": "usb_can",
            "name": "Generic python-can USB Adapter",
            "channel": "PCAN_USBBUS1",
            "available": True,
            "recommended": False,
            "description": "Configurable python-can backend adapter",
        })
    except ImportError:
        pass

    # Fallback: Virtual Telemetry Simulator (always available offline)
    adapters.append({
        "adapter_type": "simulator",
        "name": "Virtual Telemetry Simulator",
        "channel": "sim_virtual0",
        "available": True,
        "recommended": False,
        "description": "In-memory simulator supporting 10 operational profiles and fault injection",
    })

    return adapters

