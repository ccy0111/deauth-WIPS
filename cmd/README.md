# cmd

사용자가 직접 실행하는 CLI, 데몬, 서비스 진입점을 둔다. 실제 로직은 `src/`를 호출하고 이 디렉터리에는 실행 조립 코드만 최소한으로 유지한다.

`wipsd` 진입점은 `--config`로 실행환경 TOML 경로를 받고, 생략하면 `/etc/deauth-wips/wipsd.toml`을 사용한다. 설정 로드와 검증은 `src/bootstrap/settings.py`에 위임하고 검증된 인터페이스, 채널과 알림 대상 사용자 UID로 Bootstrap 공개 함수를 호출한다.

Desktop App은 별도 사용자 프로세스로 `wipsd --demo SESSION_DIR`를 실행할 수 있다. 이 모드는 로컬 테스트 소켓을 열고 시연 세션 디렉터리에 결과를 기록한다.

`notification-bridge`는 인자 없이 `notification_bridge.run()`을 호출하는 별도 사용자 세션 진입점이다. 실행 사용자의 UID와 상속된 session bus 환경을 사용한다. 자세한 계약은 [Bridge 기능 명세](../docs/design/system_architecture/notification_bridge/notification_bridge.md)를 따른다.

`desk-app`은 인자 없이 `desk_app.app.main()`을 호출하는 Desktop App 진입점이다. 설치된 앱 바로가기와 사용자별 자동 실행 항목은 이 진입점을 사용한다.

`configure-wips`는 monitor interface, 고정 채널과 알림 대상 UID를 검증해 `/etc/deauth-wips/wipsd.toml`을 원자적으로 생성한다. `sudo`로 실행하면 로그인 사용자의 `SUDO_UID`를 기본 알림 대상으로 사용한다.

`wipsctl`은 Desktop App이 Polkit `pkexec`를 통해 호출하는 제한된 권한 helper다. `enable-and-start`는 유효한 설정으로 `wipsd.service`를 활성화하고 시작한다. `stop`은 같은 서비스의 현재 실행을 정지한다.

`build-release`는 루트 `VERSION`과 선택적인 `config/debian/product-revision`을 사용해 Kali Linux용 Debian 패키지, 대응 소스 묶음, 릴리스 노트와 SHA-256 체크섬을 `release/<package-version>/`에 생성한다.

`deauth-wips-mock-streamer`는 로컬 테스트 채널에 합성 입력을 전달하고 전송 정보를 표시한다. [스트리머 빌드 및 실행 안내](../tools/demo_packet_stream/README.md)를 참고한다.
