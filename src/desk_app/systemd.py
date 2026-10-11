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
    def __init__(
        self,
        unit: str = WIPSD_SYSTEMD_UNIT,
        *,
        systemctl: str = "/usr/bin/systemctl",
        pkexec: str = "/usr/bin/pkexec",
        helper: str = "/opt/deauth-wips/cmd/wipsctl",
    ) -> None:
        self._unit = unit
        self._systemctl = systemctl
        self._pkexec = pkexec
        self._helper = helper

    def status(self) -> ServiceStatus:
        active = self._query("is-active") == "active"
        enabled = self._query("is-enabled") == "enabled"
        return ServiceStatus(active=active, enabled=enabled)

    def enable_and_start(self) -> ServiceStatus:
        result = subprocess.run(
            [self._pkexec, self._helper, "enable-and-start"],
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
            [self._systemctl, operation, self._unit],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.stdout.strip()
