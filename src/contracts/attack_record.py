"""Confirmed attack record shared by the Event Handler and Desktop App."""

from __future__ import annotations

from dataclasses import dataclass

from ._validation import require_non_empty_string, require_rfc3339_datetime


@dataclass(frozen=True, slots=True)
class AttackRecord:
    """Immutable record for one attack confirmed by the Event Handler."""

    occurred_at: str
    source_id: str
    group_key: str

    def __post_init__(self) -> None:
        require_rfc3339_datetime("occurred_at", self.occurred_at)
        require_non_empty_string("source_id", self.source_id)
        require_non_empty_string("group_key", self.group_key)
