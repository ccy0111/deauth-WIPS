# config

제품 설치 환경에 따라 달라지는 실행 설정의 예시를 둔다. 저장소의 파일은 배포 템플릿이며 실제 `wipsd`는 `/etc/deauth-wips/wipsd.toml`을 읽는다.

- [`wipsd.example.toml`](wipsd.example.toml): 무선 인터페이스, 채널과 사용자 UID 예시. `source` 생략 시 `monitor`를 사용하므로 `CHANGE_ME`를 실제 인터페이스로 바꾼 뒤 시작한다. `local` 소스에서는 `/run/deauth-wips/input.sock`을 읽는다.
- [`wipsd.service`](wipsd.service): `cmd/wipsd`를 관리하는 systemd system unit 템플릿. 패키지는 `/usr/lib/systemd/system/wipsd.service`에 설치하며 장치와 설정 준비가 끝난 뒤 사용자가 활성화한다. 최초 릴리스는 root UID에서 raw capture용 `CAP_NET_RAW`와 사용자 소유 `0600` Bridge socket 연결용 `CAP_DAC_OVERRIDE`만 유지하고 `/var/lib/deauth-wips`와 `/var/log/deauth-wips`의 상위 런타임 디렉터리를 systemd가 생성한다.
- [`deauth-wips-notification-bridge.service`](deauth-wips-notification-bridge.service): Bridge systemd user unit 템플릿. Debian 패키지는 전역 user service로 활성화하며 다음 로그인부터 사용자 session bus에서 실행한다.
- [`deauth-wips.desktop`](deauth-wips.desktop): 시스템 앱 메뉴와 Desktop App 자동 실행이 사용하는 desktop entry 템플릿
- [`io.github.ccy0111.deauth-wips.policy`](io.github.ccy0111.deauth-wips.policy): Desktop App이 제한된 `wipsctl` helper를 관리자 권한으로 실행하기 위한 Polkit 정책
- [`debian/`](debian/): `.deb` 제어 정보, conffile 선언, 설치·제거 스크립트와 사용자 안내문 템플릿

실제 장치나 사용자 식별자는 저장소에 기록하지 않는다.
