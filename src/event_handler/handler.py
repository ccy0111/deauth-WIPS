"""Event Handler orchestration using shared data contracts."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Callable

from contracts import (
    AttackRecord,
    ComponentFailure,
    DetectionResult,
    DetectionState,
    NotificationEvent,
)

from .log_writer import LogWriter
from .notification import (
    attack_notification,
    failure_notification,
)
from .notification_client import NotificationClient
from .state import AttackStateTracker


logger = logging.getLogger(__name__)


def utc_now() -> str:
    """Return the current UTC time as RFC 3339 text."""

    return (
        datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


class EventHandler:
    """Process detector results and component failures."""

    def __init__(
        self,
        log_writer: LogWriter,
        notification_client: NotificationClient,
        stop_monitoring: Callable[[], None],
        state_tracker: AttackStateTracker | None = None,
        utc_now_provider: Callable[[], str] = utc_now,
    ) -> None:
        self.log_writer = log_writer
        self.notification_client = notification_client
        self.stop_monitoring = stop_monitoring
        self.state_tracker = (
            state_tracker
            if state_tracker is not None
            else AttackStateTracker()
        )
        self.utc_now = utc_now_provider

    def handle_detection_result(
        self,
        result: DetectionResult,
    ) -> None:
        """Handle one detector result."""

        if not isinstance(result, DetectionResult):
            raise TypeError(
                "result must be a DetectionResult"
            )

        if result.state is DetectionState.ATTACK:
            self._handle_attack(result)
            return

        if result.state is DetectionState.NORMAL:
            self.state_tracker.clear(result.source_id)
            return

        if result.state is DetectionState.WARNING:
            return

        raise ValueError(
            f"unknown detection state: {result.state!r}"
        )

    def handle_component_failure(
        self,
        failure: ComponentFailure,
    ) -> None:
        """Persist and report a component failure."""

        if not isinstance(failure, ComponentFailure):
            raise TypeError(
                "failure must be a ComponentFailure"
            )

        try:
            try:
                self.log_writer.write_failure(failure)
            except Exception:
                logger.exception(
                    "Failed to persist component failure."
                )

            self._notify(failure_notification())
        finally:
            self.stop_monitoring()

    def _handle_attack(
        self,
        result: DetectionResult,
    ) -> None:
        decision = (
            self.state_tracker.register_attack_candidate(
                result
            )
        )

        if decision.first_confirmation:
            record = AttackRecord(
                occurred_at=self.utc_now(),
                source_id=result.source_id,
                group_key=result.group_key,
            )

            try:
                self.log_writer.write_attack(record)
            except Exception:
                logger.exception(
                    "Failed to persist attack record."
                )

        if decision.notification_due:
            self._notify(attack_notification())

    def _notify(
        self,
        event: NotificationEvent,
    ) -> None:
        try:
            self.notification_client.send(event)
        except Exception:
            logger.exception(
                "Failed to deliver desktop notification."
            )