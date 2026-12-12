"""
schemas.py — Typed Pydantic request & response models for the Holley EFI Copilot REST API.

Providing explicit schemas enables FastAPI OpenAPI generation and direct TypeScript
type generation for the frontend without manual drift.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


# ─── Telemetry Schemas ───────────────────────────────────────────────────────


class ChannelCatalogEntry(BaseModel):
    index: int
    name: str
    label: str
    unit: str
    category: str
    min_val: Optional[float] = None
    max_val: Optional[float] = None
    value_b_name: Optional[str] = None
    value_b_label: Optional[str] = None


class ChannelsCatalogResponse(BaseModel):
    total: int
    channels: list[ChannelCatalogEntry]


class LiveTelemetryResponse(BaseModel):
    channels: dict[str, dict[str, Any]]
    timestamp: float
    ecu_serial: Optional[int] = None


class HistoryChannelSummary(BaseModel):
    name: str
    label: str
    unit: str


class AvailableChannelsResponse(BaseModel):
    channels: list[HistoryChannelSummary]


class HistoryResponse(BaseModel):
    channel: str
    count: int
    data: list[dict[str, Any]]


class AlertsResponse(BaseModel):
    active: list[dict[str, Any]]
    recent: list[dict[str, Any]]


class DiscoveryResponse(BaseModel):
    channels: dict[int, dict[str, Any]]
    ecu_serial: Optional[int] = None


class HealthResponse(BaseModel):
    can: dict[str, Any]
    database: dict[str, Any]
    timestamp: float


# ─── Hardware Schemas ────────────────────────────────────────────────────────


class WinUsbLockInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    locked: bool = False
    processes: list[Any] = Field(default_factory=list)


class HardwareStatusResponse(BaseModel):
    interface: str
    channel: str
    bitrate: int
    is_running: bool
    ecu_serial: Optional[int] = None
    winusb_lock: WinUsbLockInfo
    stats: dict[str, Any]


class HardwareDiagnosticsLogResponse(BaseModel):
    status: str
    log_path: Optional[str] = None
    text_report: str


class HardwareAdaptersResponse(BaseModel):
    current_interface: str
    current_channel: str
    bitrate: int
    is_running: bool
    adapters: list[dict[str, Any]]


class HardwareReconnectRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    adapter_type: Optional[str] = None
    interface: Optional[str] = None
    channel: Optional[str] = None


class HardwareReconnectResponse(BaseModel):
    status: str
    message: str
    interface: Optional[str] = None
    channel: Optional[str] = None
    stats: Optional[dict[str, Any]] = None


# ─── Copilot Schemas ─────────────────────────────────────────────────────────


class CopilotAskRequest(BaseModel):
    question: str = ""
    api_key: Optional[str] = None
    datalog_path: Optional[str] = None


class CopilotSetKeyRequest(BaseModel):
    api_key: str = ""


class CopilotSetKeyResponse(BaseModel):
    status: str
    gemini_active: bool
    model: str


class CopilotSetModelRequest(BaseModel):
    model: str = ""


class CopilotSetModelResponse(BaseModel):
    status: str
    model: str
    gemini_active: bool


class CopilotResetChatResponse(BaseModel):
    status: str
    cleared_messages: int
    history_turns: int


class CopilotStatusResponse(BaseModel):
    gemini_active: bool
    model: str
    genai_installed: bool
    has_api_key: bool
    history_turns: int
    vehicle: Optional[str] = None


class CopilotSuggestionsResponse(BaseModel):
    suggestions: list[str]
