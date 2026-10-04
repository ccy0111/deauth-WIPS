"""Versioned runtime assembly values for wipsd.

These values are product defaults, not settings supplied by Linux.  Keep the
queue values aligned with the runtime queue architecture schema.
"""

from typing import Final


PACKET_CAPTURE_FRAME_SCOPE: Final[str] = "deauth"
PACKET_CAPTURE_BSSID_FILTER: Final[str | None] = None
PACKET_CAPTURE_WRITE_PATH: Final[str | None] = None

NORMALIZED_EVENT_QUEUE_MAXSIZE: Final[int] = 1024
DETECTOR_OUTPUT_QUEUE_MAXSIZE: Final[int] = 0

PACKET_CAPTURE_PUT_TIMEOUT_SECONDS: Final[float] = 0.25
DETECTOR_POLL_INTERVAL_SECONDS: Final[float] = 0.05
EVENT_HANDLER_POLL_INTERVAL_SECONDS: Final[float] = 0.05

PACKET_CAPTURE_FAILURE_PRIORITY: Final[bool] = True
