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


def run_configured(settings: RuntimeSettings) -> int:
    """Select an input source from the service configuration."""

    if settings.source == "local":
        from .local_input import run_local_input

        return run_local_input(settings.notification_user_id)
    if settings.source != "monitor" or settings.interface is None or settings.channel is None:
        raise SettingsError("invalid packet capture input settings")
    return run(interface=settings.interface, channel=settings.channel,
               notification_user_id=settings.notification_user_id)


__all__ = [
    "DEFAULT_SETTINGS_PATH",
    "RuntimeSettings",
    "SettingsError",
    "load_settings",
    "run",
    "run_configured",
]
