import logging
from typing import Any, Callable

from .log_writer import LogWriter
from .notification import (
    NotificationEvent,
    attack_notification,
    failure_notification,
)

# Detector 결과에 따라 기록·알림을 실행

class EventHandler:
    def __init__(
        self,
        log_writer: LogWriter,
        send_notification: Callable[[NotificationEvent], None],
        stop_monitoring: Callable[[], None],
    ) -> None:
        self.log_writer = log_writer
        self.send_notification = send_notification
        self.stop_monitoring = stop_monitoring

        # 같은 탐지 그룹에서 ATTACK이 연속될 때 반복 알림을 막는다.
        self._attacking_groups: set[tuple[str, str]] = set()

    def handle_detection_result(self, result: Any) -> None:
        group = (result.source_id, result.group_key)

        if result.state == "ATTACK":
            if group not in self._attacking_groups:
                self.log_writer.write_attack(result)
                self._attacking_groups.add(group)
                self._notify(attack_notification())
            return

        if result.state in ("NORMAL", "WARNING"):
            self._attacking_groups.discard(group)
            return

        raise ValueError(f"알 수 없는 탐지 상태: {result.state}")

    def handle_component_failure(self, failure: Any) -> None:
        try:
            try:
                self.log_writer.write_failure(failure)
            except Exception:
                logging.exception("감시 실패 로그 기록에 실패했습니다.")

            self._notify(failure_notification())
        finally:
            # 로그나 알림에 문제가 생겨도 감시 중단 요청은 실행한다.
            self.stop_monitoring()

    def _notify(self, event: NotificationEvent) -> None:
        try:
            self.send_notification(event)
        except Exception:
            logging.exception("데스크톱 알림 전달에 실패했습니다.")