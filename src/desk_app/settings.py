"""Desktop preferences and XDG autostart integration."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path


SUPPORTED_LANGUAGES = ("ko", "en")


@dataclass(frozen=True, slots=True)
class DesktopSettings:
    autostart: bool = False
    language: str = "ko"

    def __post_init__(self) -> None:
        if not isinstance(self.autostart, bool):
            raise ValueError("autostart must be a boolean")
        if self.language not in SUPPORTED_LANGUAGES:
            raise ValueError("unsupported language")


def settings_path() -> Path:
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return config_home / "deauth-wips" / "desktop.json"


def load_settings(path: Path | None = None) -> DesktopSettings:
    target = path or settings_path()
    if not target.exists():
        return DesktopSettings()
    values = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(values, dict) or set(values) != {"autostart", "language"}:
        raise ValueError("desktop settings have an invalid structure")
    return DesktopSettings(**values)


def save_settings(settings: DesktopSettings, path: Path | None = None) -> None:
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.tmp")
    temporary.write_text(
        json.dumps(
            {"autostart": settings.autostart, "language": settings.language},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    temporary.replace(target)


def set_autostart(enabled: bool) -> None:
    config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    entry = config_home / "autostart" / "deauth-wips.desktop"
    if not enabled:
        entry.unlink(missing_ok=True)
        return

    source_root = Path(__file__).resolve().parents[1]
    command = [
        "/usr/bin/env",
        f"PYTHONPATH={source_root}",
        sys.executable,
        "-m",
        "desk_app",
    ]
    entry.parent.mkdir(parents=True, exist_ok=True)
    contents = "\n".join(
        [
            "[Desktop Entry]",
            "Type=Application",
            "Name=Deauth WIPS",
            "Comment=Deauthentication WIPS desktop app",
            f"Exec={' '.join(_quote_desktop_argument(part) for part in command)}",
            "Terminal=false",
            "X-GNOME-Autostart-enabled=true",
            "",
        ]
    )
    temporary = entry.with_name(f".{entry.name}.tmp")
    temporary.write_text(contents, encoding="utf-8")
    temporary.replace(entry)


def _quote_desktop_argument(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    escaped = escaped.replace("$", "\\$").replace("`", "\\`")
    return f'"{escaped}"'