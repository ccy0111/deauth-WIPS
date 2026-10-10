"""Public data contracts shared by WIPS components."""

from .attack_record import AttackRecord
from .component_failure import ComponentFailure, FailureSource
from .detection_result import DetectionEvidence, DetectionResult, DetectionState
from .normalized_event import NormalizedEvent
from .notification_event import NotificationEvent
from .notification_json import (
    decode_notification_event,
    encode_notification_event,
)
from .params import (
    ATTACK_COUNT_THRESHOLD,
    ATTACK_COUNT_WINDOW_SECONDS,
    ATTACK_NOTIFICATION_INTERVAL_SECONDS,
    ATTACK_RECOVERY_SECONDS,
    ATTACK_THRESHOLD,
    BURST_GAP_SECONDS,
    DEAUTH_COUNT_THRESHOLD,
    WARNING_THRESHOLD,
    WINDOW_SIZE,
    WINDOW_STRIDE,
)
from .record_json import (
    decode_attack_record,
    decode_component_failure,
    encode_attack_record,
    encode_component_failure,
)
from .record_paths import ATTACK_RECORD_DIRECTORY, FAILURE_RECORD_DIRECTORY
from .shared_values import (
    MISSING_GROUP_KEY,
    NOTIFICATION_MAX_MESSAGE_SIZE_BYTES,
    WIPSD_SYSTEMD_UNIT,
    notification_socket_path,
)

__all__ = [
    "ATTACK_RECORD_DIRECTORY",
    "ATTACK_COUNT_THRESHOLD",
    "ATTACK_COUNT_WINDOW_SECONDS",
    "ATTACK_NOTIFICATION_INTERVAL_SECONDS",
    "ATTACK_RECOVERY_SECONDS",
    "ATTACK_THRESHOLD",
    "BURST_GAP_SECONDS",
    "DEAUTH_COUNT_THRESHOLD",
    "FAILURE_RECORD_DIRECTORY",
    "MISSING_GROUP_KEY",
    "NOTIFICATION_MAX_MESSAGE_SIZE_BYTES",
    "WIPSD_SYSTEMD_UNIT",
    "AttackRecord",
    "ComponentFailure",
    "DetectionEvidence",
    "DetectionResult",
    "DetectionState",
    "FailureSource",
    "NormalizedEvent",
    "NotificationEvent",
    "WARNING_THRESHOLD",
    "WINDOW_SIZE",
    "WINDOW_STRIDE",
    "decode_attack_record",
    "decode_component_failure",
    "decode_notification_event",
    "encode_attack_record",
    "encode_component_failure",
    "encode_notification_event",
    "notification_socket_path",
]
