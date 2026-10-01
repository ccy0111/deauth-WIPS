"""Basic Event Handler using shared contract models."""

import logging
from typing import Callable

from contracts import (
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


logger = logging.getLogger(__name__)


class EventHandler:
    def __init__(
        self,
        log_writer: LogWriter,
        send_notification: Callable[
            [NotificationEvent],
            None,
        ],
        stop_monitoring: Callable[[], None],
    ) -> None:
        self.log_writer = log_writer
        self.send_notification = send_notification
        self.stop_monitoring = stop_monitoring

        self._attacking_groups: set[
            tuple[str, str]
        ] = set()

    def handle_detection_result(
        self,
        result: DetectionResult,
    ) -> None:
        group = (
            result.source_id,
            result.group_key,
        )

        if result.state is DetectionState.ATTACK:
            if group not in self._attacking_groups:
                self.log_writer.write_attack(result)
                self._attacking_groups.add(group)
                self._notify(attack_notification())
            return

        if result.state in {
            DetectionState.NORMAL,
            DetectionState.WARNING,
        }:
            self._attacking_groups.discard(group)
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