"""Versioned records shared by input adapters and artifact serialization."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


EVENT_SCHEMA_VERSION = "1.0"
GROUND_TRUTH_SCHEMA_VERSION = "1.0"


@dataclass(frozen=True, slots=True)
class NormalizedEvent:
    """A label-free event consumed by the detector core."""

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

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class GroundTruth:
    """Evaluation-only annotation that must never enter NormalizedEvent."""

    schema_version: str
    source_id: str
    event_id: str
    start_time: float
    end_time: float
    label: str
    label_source: str
    source_record_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class QualityReport:
    """Non-fatal parse and missing-value observations for one source."""

    source_id: str
    input_rows: int = 0
    emitted_events: int = 0
    emitted_ground_truth: int = 0
    skipped_rows: int = 0
    missing_by_field: dict[str, int] = field(default_factory=dict)
    conversion_failures: dict[str, int] = field(default_factory=dict)

    def missing(self, name: str) -> None:
        self.missing_by_field[name] = self.missing_by_field.get(name, 0) + 1

    def failed(self, name: str) -> None:
        self.conversion_failures[name] = self.conversion_failures.get(name, 0) + 1

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class AdapterOutput:
    events: list[NormalizedEvent]
    ground_truth: list[GroundTruth]
    quality: QualityReport
    metadata: dict[str, Any]
