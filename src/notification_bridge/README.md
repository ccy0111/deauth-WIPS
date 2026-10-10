# Notification Bridge

[원본 기능 명세](../../docs/design/system_architecture/notification_bridge/notification_bridge.md)를 구현한 사용자 세션 어댑터다. 실행 진입점은 `cmd/notification-bridge`, 공개 실행 함수는 `notification_bridge.run() -> int`다.

Python 문법, NotificationEvent JSON/wire 계약, D-Bus 메시지 인자·signature, 공개 인터페이스와 service 템플릿 계약 검사 11개를 통과했다. 일회성 검사 파일은 `tests/test_notification_bridge_interfaces_v2.py`다.

소켓 런타임, timeout·종료, 보안 시나리오와 실제 Linux systemd·D-Bus 통합 검증은 아직 수행하지 않았다. 후속 검증은 [검증 요구사항](../../docs/design/system_architecture/notification_bridge/testing.md)을 따른다. D-Bus 연결 제한시간과 인증 중 EOF 처리를 위한 `dbus-next` 0.2.x 호환 코드도 이때 실제 연결로 검증해야 한다.

테스트 의존성은 `tests/` 안에만 설치한다. 제품 실행 환경에서는 저장소 `requirements.txt`의 의존성을 별도로 설치해야 한다.
