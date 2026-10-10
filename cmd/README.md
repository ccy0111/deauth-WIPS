# cmd

사용자가 직접 실행하는 CLI, 데몬, 서비스 진입점을 둔다. 실제 로직은 `src/`를 호출하고 이 디렉터리에는 실행 조립 코드만 최소한으로 유지한다.

`wipsd` 진입점은 `--config`로 실행환경 TOML 경로를 받고, 생략하면 `/etc/deauth-wips/wipsd.toml`을 사용한다. 설정 로드와 검증은 `src/bootstrap/settings.py`에 위임하고 검증된 인터페이스, 채널과 알림 대상 사용자 UID로 Bootstrap 공개 함수를 호출한다.

`notification-bridge`는 인자 없이 `notification_bridge.run()`을 호출하는 별도 사용자 세션 진입점이다. 실행 사용자의 UID와 상속된 session bus 환경을 사용한다. 자세한 계약은 [Bridge 기능 명세](../docs/design/system_architecture/notification_bridge/notification_bridge.md)를 따른다.
