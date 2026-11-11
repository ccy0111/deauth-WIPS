"""Compose the monitoring pipeline with the local synthetic input."""

from contracts import NotificationEvent
from contracts.record_paths import LOCAL_ATTACK_RECORD_DIRECTORY, LOCAL_FAILURE_RECORD_DIRECTORY
from event_handler import LogWriter, NotificationClient
from packet_capture.mock_input import DEFAULT_INPUT_DIRECTORY, LocalMockSource

from .runtime import run_pipeline


class LocalInputNotificationClient(NotificationClient):
    def send(self, event: NotificationEvent) -> None:
        super().send(NotificationEvent(title=f"[TEST] {event.title}", body=event.body))


def run_local_input(user_id: int) -> int:
    return run_pipeline(
        lambda: LocalMockSource(DEFAULT_INPUT_DIRECTORY, allowed_uid=user_id),
        lambda: LogWriter(attack_directory=LOCAL_ATTACK_RECORD_DIRECTORY,
                          failure_directory=LOCAL_FAILURE_RECORD_DIRECTORY),
        lambda: LocalInputNotificationClient(user_id),
    )
