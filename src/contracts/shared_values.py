"""Stable values referenced across independently implemented components."""

from pathlib import Path


MISSING_GROUP_KEY = "<missing>"
WIPSD_SYSTEMD_UNIT = "wipsd.service"
NOTIFICATION_MAX_MESSAGE_SIZE_BYTES = 65536


def notification_socket_path(user_id: int) -> Path:
    """Return the Notification Bridge socket path for a Linux user session."""

    if isinstance(user_id, bool) or not isinstance(user_id, int):
        raise TypeError("user_id must be an integer")
    if user_id < 0:
        raise ValueError("user_id must be greater than or equal to zero")
    return Path("/run/user") / str(user_id) / "deauth-wips" / "notification.sock"
