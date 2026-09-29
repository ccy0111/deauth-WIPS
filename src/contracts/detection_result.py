"""Detector output consumed by the Event Handler."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ._validation import (
    require_integer,
    require_non_empty_string,
    require_number,
)


class DetectionState(str, Enum):
    """State assigned to one Window and BSSID group."""

    NORMAL = "NORMAL"
    WARNING = "WARNING"
    ATTACK = "ATTACK"


@dataclass(frozen=True, slots=True)
class DetectionEvidence:
    """Counts supporting one deauthentication burst decision."""

    raw_deauth_count: int
    deduplicated_deauth_count: int
    duplicate_retry_count: int
    maximum_burst_count: int

    def __post_init__(self) -> None:
        require_integer("raw_deauth_count", self.raw_deauth_count)
        require_integer(
            "deduplicated_deauth_count", self.deduplicated_deauth_count
        )
        require_integer("duplicate_retry_count", self.duplicate_retry_count)
        require_integer("maximum_burst_count", self.maximum_burst_count)

        expected_duplicates = (
            self.raw_deauth_count - self.deduplicated_deauth_count
        )
        if self.duplicate_retry_count != expected_duplicates:
            raise ValueError(
                "duplicate_retry_count must equal raw_deauth_count minus "
                "deduplicated_deauth_count"
            )
        if self.maximum_burst_count > self.deduplicated_deauth_count:
            raise ValueError(
                "maximum_burst_count must not exceed "
                "deduplicated_deauth_count"
            )


@dataclass(frozen=True, slots=True)
class DetectionResult:
    """Detector decision for one completed Window and BSSID group."""

    source_id: str
    window_start: float
    window_end: float
    group_key: str
    state: DetectionState
    score: float
    evidence: DetectionEvidence

    def __post_init__(self) -> None:
        require_non_empty_string("source_id", self.source_id)
        require_number("window_start", self.window_start)
        require_number("window_end", self.window_end)
        if self.window_end <= self.window_start:
            raise ValueError("window_end must be later than window_start")
        require_non_empty_string("group_key", self.group_key)
        if not isinstance(self.state, DetectionState):
            raise TypeError("state must be a DetectionState")
        require_number("score", self.score)
        if not 0 <= self.score <= 1:
            raise ValueError("score must be between 0 and 1")
        if not isinstance(self.evidence, DetectionEvidence):
            raise TypeError("evidence must be DetectionEvidence")
