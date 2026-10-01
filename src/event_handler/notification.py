"""NotificationEvent factories used by the Event Handler."""

from contracts import NotificationEvent


def attack_notification() -> NotificationEvent:
    return NotificationEvent(
        title="공격이 탐지되었습니다",
        body=(
            "Deauthentication 공격이 탐지되었습니다. "
            "네트워크 연결 상태를 확인하세요."
        ),
    )


def failure_notification() -> NotificationEvent:
    return NotificationEvent(
        title="네트워크 감시가 중단되었습니다",
        body=(
            "감시 기능에 문제가 발생했습니다. "
            "프로그램 상태를 확인하세요."
        ),
    )

def attack_notification() -> NotificationEvent:
    return NotificationEvent(
        title="공격이 탐지되었습니다",
        body="Deauth 공격이 탐지되었습니다. 네트워크 연결 상태를 확인하세요.",
    )


def failure_notification() -> NotificationEvent:
    return NotificationEvent(
        title="네트워크 감시가 중단되었습니다",
        body="감시 기능에 문제가 발생했습니다. 프로그램 상태를 확인하세요.",
    )