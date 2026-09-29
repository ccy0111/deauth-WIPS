"""Fatal component failure consumed by the Event Handler."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from ._validation import require_non_empty_string, require_rfc3339_datetime


class FailureSource(str, Enum):
    """Component that can no longer continue monitoring."""

    PACKET_CAPTURE = "packet_capture"
    DETECTOR = "detector"


@dataclass(frozen=True, slots=True)
class ComponentFailure:
    """Notification that a daemon component cannot continue monitoring."""

    source: FailureSource
    occurred_at: str
    diagnostic_message: str

    def __post_init__(self) -> None:
        if not isinstance(self.source, FailureSource):
            raise TypeError("source must be a FailureSource")
        require_rfc3339_datetime("occurred_at", self.occurred_at)
        require_non_empty_string("diagnostic_message", self.diagnostic_message)
