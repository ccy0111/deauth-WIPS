"""Compose the product pipeline with its local, unprivileged demo input."""

import os
from pathlib import Path

from contracts import NotificationEvent
from contracts.demo_paths import demo_directory, require_private_directory
from event_handler import LogWriter, NotificationClient
from packet_capture.mock_input import LocalMockSource

from .runtime import run_pipeline


class DemoNotificationClient(NotificationClient):
    def send(self, event: NotificationEvent) -> None:
        super().send(NotificationEvent(title=f"[DEMO] {event.title}", body=event.body))


def run_demo(records: Path) -> int:
    directory = demo_directory()
    if records.parent != directory or not records.name.startswith("session-"):
        raise ValueError("demo records must be in a private session directory")
    require_private_directory(records)
    return run_pipeline(
        lambda: LocalMockSource(directory),
        lambda: LogWriter(attack_directory=records / "attacks", failure_directory=records / "failures"),
        lambda: DemoNotificationClient(os.geteuid()),
    )
