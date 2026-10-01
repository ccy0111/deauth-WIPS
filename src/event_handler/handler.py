"""Basic Event Handler using shared contract models."""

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
from .state import AttackStateTracker


logger = logging.getLogger(__name__)


def utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


class EventHandler:
    def __init__(
        self,
        log_writer: LogWriter,
        send_notification: Callable[
            [NotificationEvent],
            None,
        ],
        stop_monitoring: Callable[[], None],
        state_tracker: AttackStateTracker,
        utc_now_provider: Callable[[], str] = utc_now,
    ) -> None:
        self.log_writer = log_writer
        self.send_notification = send_notification
        self.stop_monitoring = stop_monitoring
        self.state_tracker = state_tracker
        self.utc_now = utc_now_provider

    def handle_detection_result(
        self,
        result: DetectionResult,
    ) -> None:
        if result.state is DetectionState.ATTACK:
            decision = (
                self.state_tracker
                .register_attack_candidate(result)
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
                        "공격 기록 저장에 실패했습니다."
                    )

            if decision.notification_due:
                self._notify(attack_notification())

            return

        if result.state is DetectionState.NORMAL:
            self.state_tracker.clear(result.source_id)
            return

        if result.state is DetectionState.WARNING:
            return

        raise ValueError(
            f"알 수 없는 탐지 상태: {result.state!r}"
        )

    def handle_component_failure(
        self,
        failure: ComponentFailure,
    ) -> None:
        try:
            try:
                self.log_writer.write_failure(failure)
            except Exception:
                logger.exception(
                    "감시 실패 로그 기록에 실패했습니다."
                )

            self._notify(failure_notification())
        finally:
            self.stop_monitoring()

    def _notify(
        self,
        event: NotificationEvent,
    ) -> None:
        try:
            self.send_notification(event)
        except Exception:
            logger.exception(
                "데스크톱 알림 전달에 실패했습니다."
            )