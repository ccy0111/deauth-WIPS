# Fake D-Bus Notification Service

Notification Bridge의 Linux 블랙박스 테스트에서 실제 데스크톱 알림 서버를 대신한다. private D-Bus session bus의 `org.freedesktop.Notifications` 이름을 소유하고, `Notify(susssasa{sv}i) → u` 호출을 JSON Lines로 기록한다.

- `success`: 호출을 기록하고 알림 ID를 반환한다.
- `delay`: 호출을 기록한 뒤 지정 시간만큼 응답을 늦춘다.
- `error`: 호출을 기록하고 D-Bus 오류를 반환한다.
- `disconnect`: 호출을 기록하고 응답 전에 bus 연결을 끊는다.

Kali Linux에서 `dbus-run-session`으로 만든 private session bus 안에서 실행한다. 테스트 데이터만 사용하며 실제 사용자 session bus와 팝업 알림에는 접근하지 않는다. 이 도구는 Bridge의 D-Bus 호출 경계를 검증하며, 연결·인증 단계 timeout은 별도의 응답 없는 Unix socket 대역으로 검증한다.

구현과 실행 방법은 [`tools/fake_dbus_notification_service/README.md`](../../../../tools/fake_dbus_notification_service/README.md)를 따른다.
