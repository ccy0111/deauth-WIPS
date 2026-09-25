"""Public, dependency-free data contracts for the detector core."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite
from typing import Any, Mapping


class DetectionState(str, Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    ATTACK = "ATTACK"


@dataclass(frozen=True, slots=True)
class NormalizedEvent:
    schema_version: str
    source_id: str
    source_record_id: str
    event_time: float
    frame_type: int | None = None
    frame_subtype: int | None = None
    sa: str | None = None
    da: str | None = None
    bssid: str | None = None
    ta: str | None = None
    ra: str | None = None
    sequence_number: int | None = None
    retry: bool | None = None
    protected: bool | None = None
    reason_code: int | None = None
    signal_dbm: float | None = None
    channel: float | None = None
    frequency: float | None = None

    def __post_init__(self) -> None:
        if not self.schema_version or not self.source_id or not self.source_record_id:
            raise ValueError("event identifiers and schema_version must be non-empty")
        if not isfinite(self.event_time):
            raise ValueError("event_time must be finite")


@dataclass(frozen=True, slots=True)
class Window:
    source_id: str
    group_key: str
    start: float
    end: float
    events: tuple[NormalizedEvent, ...]


@dataclass(frozen=True, slots=True)
class DetectionResult:
    experiment_id: str
    source_id: str
    window_start: float
    window_end: float
    group_key: str
    state: DetectionState
    normalized_score: float
    activated_rule_ids: tuple[str, ...]
    config_hash: str
    evidence: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
