"""Public interface for the Event Handler package."""

from .handler import EventHandler
from .log_writer import LogWriter
from .notification import (
    attack_notification,
    failure_notification,
)
from .notification_client import (
    NotificationClient,
    NotificationDeliveryError,
)
from .state import (
    AttackDecision,
    AttackStateTracker,
)

__all__ = [
    "AttackDecision",
    "AttackStateTracker",
    "EventHandler",
    "LogWriter",
    "NotificationClient",
    "NotificationDeliveryError",
    "attack_notification",
    "failure_notification",
]