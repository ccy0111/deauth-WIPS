"""Runtime assembly for the wipsd process."""

from .settings import (
    DEFAULT_SETTINGS_PATH,
    RuntimeSettings,
    SettingsError,
    load_settings,
)


def run(*, interface: str, channel: int, notification_user_id: int) -> int:
    """Load packet dependencies only when a monitoring run actually starts."""

    from .runtime import run as run_runtime

    return run_runtime(
        interface=interface,
        channel=channel,
        notification_user_id=notification_user_id,
    )

__all__ = [
    "DEFAULT_SETTINGS_PATH",
    "RuntimeSettings",
    "SettingsError",
    "load_settings",
    "run",
]
