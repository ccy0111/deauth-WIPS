"""Load installation-specific inputs for the wipsd Bootstrap."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 compatibility
    import tomli as tomllib


DEFAULT_SETTINGS_PATH = Path("/etc/deauth-wips/wipsd.toml")


class SettingsError(ValueError):
    """Raised when the wipsd settings cannot be loaded or validated."""


@dataclass(frozen=True, slots=True)
class RuntimeSettings:
    """Validated installation-specific inputs for one wipsd execution."""

    interface: str | None
    channel: int | None
    notification_user_id: int
    source: str = "monitor"


def load_settings(
    path: str | Path = DEFAULT_SETTINGS_PATH,
) -> RuntimeSettings:
    """Read a strict TOML settings file without starting runtime resources."""

    settings_path = Path(path)
    try:
        with settings_path.open("rb") as stream:
            document = tomllib.load(stream)
    except OSError as error:
        raise SettingsError("could not read wipsd settings") from error
    except tomllib.TOMLDecodeError as error:
        raise SettingsError("wipsd settings are not valid TOML") from error

    root = _require_table("settings", document)
    _require_exact_keys(root, {"packet_capture", "notification"}, "settings")

    packet_capture = _require_table(
        "packet_capture",
        root["packet_capture"],
    )
    source = packet_capture.get("source", "monitor")
    if source not in ("monitor", "local"):
        raise SettingsError("packet_capture.source must be monitor or local")
    expected = {"source"} if "source" in packet_capture else set()
    if source == "monitor" or "interface" in packet_capture or "channel" in packet_capture:
        expected.update(("interface", "channel"))
    _require_exact_keys(packet_capture, expected, "packet_capture")

    notification = _require_table(
        "notification",
        root["notification"],
    )
    _require_exact_keys(
        notification,
        {"user_id"},
        "notification",
    )

    interface = channel = None
    if "interface" in expected:
        interface = packet_capture["interface"]
        if not isinstance(interface, str) or not interface.strip():
            raise SettingsError("packet_capture.interface must be a non-empty string")
        channel = _require_integer("packet_capture.channel", packet_capture["channel"])
        if channel < 1:
            raise SettingsError("packet_capture.channel must be greater than zero")

    notification_user_id = _require_integer(
        "notification.user_id",
        notification["user_id"],
    )
    if notification_user_id < 0:
        raise SettingsError("notification.user_id cannot be negative")

    return RuntimeSettings(
        interface=interface,
        channel=channel,
        notification_user_id=notification_user_id,
        source=source,
    )


def _require_table(name: str, value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SettingsError(f"{name} must be a table")
    return value


def _require_exact_keys(
    table: dict[str, Any],
    expected: set[str],
    name: str,
) -> None:
    actual = set(table)
    if actual != expected:
        missing = sorted(expected - actual)
        unknown = sorted(actual - expected)
        details: list[str] = []
        if missing:
            details.append(f"missing {', '.join(missing)}")
        if unknown:
            details.append(f"unknown {', '.join(unknown)}")
        raise SettingsError(f"{name} has invalid fields: {'; '.join(details)}")


def _require_integer(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SettingsError(f"{name} must be an integer")
    return value
