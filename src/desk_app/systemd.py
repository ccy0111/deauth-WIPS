"""systemd requests made by the Desktop App."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

from contracts import WIPSD_SYSTEMD_UNIT


@dataclass(frozen=True, slots=True)
class ServiceStatus:
    active: bool
    enabled: bool


class SystemdService:
    def __init__(self, unit: str = WIPSD_SYSTEMD_UNIT) -> None:
        self._unit = unit

    def status(self) -> ServiceStatus:
        active = self._query("is-active") == "active"
        enabled = self._query("is-enabled") == "enabled"
        return ServiceStatus(active=active, enabled=enabled)

    def enable_and_start(self) -> ServiceStatus:
        result = subprocess.run(
            ["systemctl", "enable", "--now", self._unit],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise RuntimeError(detail or "systemctl could not start the service")
        return self.status()

    def _query(self, operation: str) -> str:
        result = subprocess.run(
            ["systemctl", operation, self._unit],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.stdout.strip()