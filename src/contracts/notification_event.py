"""User notification emitted through the Notification Bridge."""

from __future__ import annotations

from dataclasses import dataclass

from ._validation import require_non_empty_string


@dataclass(frozen=True, slots=True)
class NotificationEvent:
    """Title and body shown by the Linux desktop notification service."""

    title: str
    body: str

    def __post_init__(self) -> None:
        require_non_empty_string("title", self.title)
        require_non_empty_string("body", self.body)
