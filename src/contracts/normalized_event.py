"""Packet Capture output consumed by the Detector."""

from __future__ import annotations

from dataclasses import dataclass

from ._validation import (
    require_non_empty_string,
    require_number,
    require_optional_boolean,
    require_optional_integer,
    require_optional_string,
)


@dataclass(frozen=True, slots=True)
class NormalizedEvent:
    """One packet represented with the fields used by attack detection."""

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
        require_non_empty_string("source_id", self.source_id)
        require_non_empty_string("source_record_id", self.source_record_id)
        require_number("event_time", self.event_time)
        require_optional_integer("frame_type", self.frame_type)
        require_optional_integer("frame_subtype", self.frame_subtype)
        require_optional_string("sa", self.sa)
        require_optional_string("da", self.da)
        require_optional_string("bssid", self.bssid)
        require_optional_integer(
            "sequence_number", self.sequence_number, maximum=4095
        )
        require_optional_boolean("retry", self.retry)
