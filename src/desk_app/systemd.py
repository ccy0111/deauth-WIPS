"""systemd requests made by the Desktop App."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

from contracts import WIPSD_SYSTEMD_UNIT


@dataclass(frozen=True, slots=True)
class ServiceStatus:
    active: bool
    enabled: bool
    transitioning: bool = False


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
        state = self._query("is-active")
        running = state in {"active", "reloading", "refreshing"}
        transitioning = state in {"activating", "deactivating", "maintenance"}
        if not (running or transitioning or state in {"inactive", "failed"}):
            raise RuntimeError(f"unexpected monitoring service state: {state or '(empty)'}")
        enabled = self._query("is-enabled") == "enabled"
        return ServiceStatus(active=running, enabled=enabled, transitioning=transitioning)

    def enable_and_start(self) -> ServiceStatus:
        return self._request("enable-and-start")

    def stop(self) -> ServiceStatus:
        return self._request("stop")

    def _request(self, action: str) -> ServiceStatus:
        result = subprocess.run(
            [self._pkexec, self._helper, action],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise RuntimeError(detail or "could not change the monitoring service state")
        return self.status()

    def _query(self, operation: str) -> str:
        result = subprocess.run(
            [self._systemctl, operation, self._unit],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if operation == "is-active" and (not result.stdout.strip() or result.returncode == 4):
            detail = (result.stderr or "").strip()
            raise RuntimeError(detail or "could not read the monitoring service state")
        return result.stdout.strip()
