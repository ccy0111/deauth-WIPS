# config

제품 설치 환경에 따라 달라지는 실행 설정의 예시를 둔다. 저장소의 파일은 배포 템플릿이며 실제 `wipsd`는 `/etc/deauth-wips/wipsd.toml`을 읽는다.

- [`wipsd.example.toml`](wipsd.example.toml): 무선 인터페이스, 채널과 단일 알림 대상 사용자 UID 예시
- [`deauth-wips-notification-bridge.service`](deauth-wips-notification-bridge.service): Bridge systemd user unit 템플릿. `ExecStart`의 `/opt/deauth-wips`는 설치 경로 예시이며 실제 설치된 Python과 `cmd/notification-bridge`의 절대 경로로 지정한다. 이 파일을 추가하는 것만으로 서비스가 설치·활성화되지는 않는다.

실제 장치나 사용자 식별자는 저장소에 기록하지 않는다.
