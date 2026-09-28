"""Public data contracts shared by the detector development pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class GroundTruthLabel(str, Enum):
    NORMAL = "Normal"
    DEAUTH = "Deauth"


class DetectionState(str, Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    ATTACK = "ATTACK"


class JsonModel:
    """Convert a contract dataclass into JSON-serializable primitives."""

    def to_dict(self) -> dict[str, Any]:
        return _json_value(asdict(self))


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _require_non_empty(name: str, value: str) -> None:
    if not value:
        raise ValueError(f"{name} must not be empty")


def _require_non_negative(name: str, value: int | float) -> None:
    if value < 0:
        raise ValueError(f"{name} must be greater than or equal to 0")


def _require_unit_interval(name: str, value: float | None) -> None:
    if value is not None and not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class NormalizedEvent(JsonModel):
    source_id: str
    source_record_id: str
    event_time: float
    frame_type: int | None
    frame_subtype: int | None
    sa: str | None
    da: str | None
    bssid: str | None
    sequence_number: int | None
    retry: bool | None

    def __post_init__(self) -> None:
        _require_non_empty("source_id", self.source_id)
        _require_non_empty("source_record_id", self.source_record_id)
        if self.frame_type is not None:
            _require_non_negative("frame_type", self.frame_type)
        if self.frame_subtype is not None:
            _require_non_negative("frame_subtype", self.frame_subtype)
        if self.sequence_number is not None and not 0 <= self.sequence_number <= 4095:
            raise ValueError("sequence_number must be between 0 and 4095")


@dataclass(frozen=True, slots=True)
class GroundTruth(JsonModel):
    source_id: str
    source_record_id: str
    event_time: float
    group_key: str
    label: GroundTruthLabel

    def __post_init__(self) -> None:
        _require_non_empty("source_id", self.source_id)
        _require_non_empty("source_record_id", self.source_record_id)
        _require_non_empty("group_key", self.group_key)


@dataclass(frozen=True, slots=True)
class DetectorParams(JsonModel):
    window_size: float
    window_stride: float
    deauth_count_threshold: int
    burst_gap_seconds: float
    warning_threshold: float
    attack_threshold: float
    attack_count_threshold: int

    def __post_init__(self) -> None:
        if self.window_size <= 0:
            raise ValueError("window_size must be greater than 0")
        if self.window_stride <= 0:
            raise ValueError("window_stride must be greater than 0")
        if self.deauth_count_threshold < 1:
            raise ValueError("deauth_count_threshold must be at least 1")
        if self.burst_gap_seconds <= 0:
            raise ValueError("burst_gap_seconds must be greater than 0")
        _require_unit_interval("warning_threshold", self.warning_threshold)
        if not 0 < self.attack_threshold <= 1:
            raise ValueError("attack_threshold must be greater than 0 and at most 1")
        if self.attack_count_threshold < 1:
            raise ValueError("attack_count_threshold must be at least 1")
        if self.window_stride > self.window_size:
            raise ValueError("window_stride must not exceed window_size")
        if self.burst_gap_seconds > self.window_size:
            raise ValueError("burst_gap_seconds must not exceed window_size")
        if self.warning_threshold >= self.attack_threshold:
            raise ValueError("warning_threshold must be lower than attack_threshold")


@dataclass(frozen=True, slots=True)
class DetectionEvidence(JsonModel):
    raw_deauth_count: int
    deduplicated_deauth_count: int
    duplicate_retry_count: int
    maximum_burst_count: int

    def __post_init__(self) -> None:
        for name in (
            "raw_deauth_count",
            "deduplicated_deauth_count",
            "duplicate_retry_count",
            "maximum_burst_count",
        ):
            _require_non_negative(name, getattr(self, name))


@dataclass(frozen=True, slots=True)
class DetectionResult(JsonModel):
    source_id: str
    window_start: float
    window_end: float
    group_key: str
    state: DetectionState
    score: float
    evidence: DetectionEvidence

    def __post_init__(self) -> None:
        _require_non_empty("source_id", self.source_id)
        _require_non_empty("group_key", self.group_key)
        if self.window_end <= self.window_start:
            raise ValueError("window_end must be later than window_start")
        _require_unit_interval("score", self.score)


@dataclass(frozen=True, slots=True)
class EvaluationResult(JsonModel):
    detector_params: DetectorParams
    true_positive: int
    true_negative: int
    false_positive: int
    false_negative: int
    precision: float | None
    recall: float | None
    f1: float | None
    evaluated_windows: int
    warning_count: int
    warning_rate: float | None

    def __post_init__(self) -> None:
        for name in (
            "true_positive",
            "true_negative",
            "false_positive",
            "false_negative",
            "evaluated_windows",
            "warning_count",
        ):
            _require_non_negative(name, getattr(self, name))
        for name in ("precision", "recall", "f1", "warning_rate"):
            _require_unit_interval(name, getattr(self, name))
