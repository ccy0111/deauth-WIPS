# 최초 릴리스 범위와 배치 경로

이 문서는 deauth-WIPS 최초 Linux 제품 릴리스에 포함할 실행 구성 요소와 Kali Linux 설치 경로를 정의한다.

최초 릴리스 버전은 `0.1.0`이다. 이후 빌더와 GitHub Release는 저장소 루트 `VERSION`을 버전 원본으로 사용한다.

## 릴리스 범위

최초 릴리스는 한 컴퓨터에서 한 명의 데스크톱 사용자가 사용하는 Kali Linux 환경을 대상으로 하며 다음 구성 요소를 포함한다.

- `wipsd`: Packet Capture, Detector와 Event Handler를 조립한 시스템 데몬
- Notification Bridge: 시스템 데몬의 알림을 사용자 D-Bus session bus로 전달하는 사용자 서비스
- Desktop App: `wipsd.service`를 제어하고 공격 기록을 조회하는 그래픽 프로그램
- 세 프로그램이 공유하는 `contracts`, 제품 버전에 고정된 탐지 파라미터와 Debian 런타임 의존성
- `wipsd` 시스템 unit, Notification Bridge 사용자 unit, 기본 설정 파일, 앱 바로가기와 아이콘

제품은 Kali/Debian의 시스템 Python과 패키지 의존성을 사용한다.

## 배치 경로

| 구분 | 설치 또는 생성 경로 | 원칙 |
|---|---|---|
| 프로그램 본체 | `/opt/deauth-wips/` | 릴리스의 런타임 `src/`, `cmd/`와 `VERSION`을 둔다. |
| 시스템 설정 | `/etc/deauth-wips/wipsd.toml` | 입력 소스, 무선 인터페이스, 채널과 사용자 UID를 저장한다. 제품 설정 예시는 `config/wipsd.example.toml`을 사용한다. |
| `wipsd` 시스템 unit | `/usr/lib/systemd/system/wipsd.service` | 패키지가 제공하는 시스템 데몬 unit이다. 관리자는 `/etc/systemd/system/`의 drop-in으로 재정의한다. |
| Bridge 사용자 unit | `/usr/lib/systemd/user/deauth-wips-notification-bridge.service` | 로그인 사용자의 systemd user manager가 Notification Bridge를 관리한다. |
| 공격 기록 | `/var/lib/deauth-wips/records/attacks/` | `ATTACK_RECORD_DIRECTORY` 공개 계약의 실제 경로다. Event Handler가 생성하고 Desktop App은 읽기만 한다. |
| 실패 기록 | `/var/log/deauth-wips/failures/` | `FAILURE_RECORD_DIRECTORY` 공개 계약의 실제 경로다. Event Handler가 생성 |
| 세션 socket | `/run/user/{uid}/deauth-wips/notification.sock` | 사용자 세션마다 생성되는 임시 경로. Bridge user unit이 런타임 디렉터리를 관리하며 설치 파일로 보존하지 않는다. |
| 로컬 입력 소켓 | `/run/deauth-wips/input.sock` | `wipsd`가 로컬 입력으로 설정된 동안 열리는 합성 입력 경계다. |
| 로컬 입력 기록 | `/var/lib/deauth-wips/records/local-input/attacks/`, `/var/log/deauth-wips/local-input/failures/` | 운영 무선 입력과 분리한 공격·실패 기록이다. |
| 앱 바로가기 | `/usr/share/applications/deauth-wips.desktop` | Desktop App을 사용자 메뉴에서 실행하는 시스템 공용 desktop entry다. |
| 앱 아이콘 | `/usr/share/icons/hicolor/scalable/apps/deauth-wips.svg` | desktop entry가 `deauth-wips` 이름으로 참조하는 시스템 공용 아이콘이다. |
| Polkit 정책 | `/usr/share/polkit-1/actions/io.github.ccy0111.deauth-wips.policy` | Desktop App이 제한된 `wipsctl` helper로 데몬 시작과 정지를 요청하게 한다. |
| 사용자 앱 설정 | `${XDG_CONFIG_HOME:-~/.config}/deauth-wips/desktop.json` | Desktop App이 사용자별 언어와 자동 실행 설정을 저장한다. |
| 사용자 자동 실행 항목 | `${XDG_CONFIG_HOME:-~/.config}/autostart/deauth-wips.desktop` | 사용자가 자동 실행을 활성화했을 때 Desktop App이 생성·제거한다. |

`/var/lib/deauth-wips`와 `/var/log/deauth-wips`는 각각 영속 데이터와 실패 기록의 상위 루트다. 실제 파일은 기존 공개 인터페이스에 맞춰 `records/attacks/`와 `failures/` 하위에 기록하므로 계약 변경은 필요하지 않다.

## 설치와 업데이트 원칙

- 설치기는 프로그램 본체, 설정, systemd unit, 바로가기와 아이콘을 배치한다. `wipsd.service`는 `/var/lib/deauth-wips`를 mode `0755`, `/var/log/deauth-wips`를 mode `0700`으로 생성하고 Event Handler가 계약에 정의된 하위 디렉터리를 만든다.
- 기본 설정은 실제 장치 대신 `CHANGE_ME`를 포함한다. 설치 과정은 `wipsd`를 자동 시작하지 않으며 사용자가 `deauth-wips-configure`로 interface, 채널과 알림 대상 UID를 확정한 뒤 시작한다.
- Desktop App은 `pkexec`로 `wipsctl enable-and-start` 또는 `wipsctl stop`을 요청한다. helper는 root 권한을 확인하고, 시작할 때는 설정도 검증한다. 정지는 `wipsd.service`의 현재 실행만 멈춘다.
- `wipsd`는 root로 실행하되 capability bounding set을 raw packet capture용 `CAP_NET_RAW`와 대상 사용자의 보호된 Bridge socket에 연결하기 위한 `CAP_DAC_OVERRIDE`로 제한한다. Bridge는 `SO_PEERCRED`에서 UID `0`인 peer만 허용한다.
- Notification Bridge user unit은 Debian의 `deb-systemd-helper --user`로 활성화하고 `deb-systemd-invoke --user`로 현재 실행 중인 user manager에도 시작을 요청한다. 접근할 수 없는 세션은 다음 로그인부터 시작한다.
- 실행 중 생성되는 socket은 패키지에 포함하지 않으며 systemd user service와 Bridge가 생성·정리한다.
- 업데이트는 `/opt/deauth-wips`의 버전 코드와 시스템 공용 자원을 교체하되 시스템 설정, 공격·실패 기록과 사용자 설정은 유지한다.
- 일반 제거는 설정과 영속 기록을 보존한다. 해당 데이터를 삭제하는 purge 동작은 일반 제거와 명시적으로 구분한다.
- 별도 Bridge 로그 파일은 만들지 않는다. Bridge 진단은 user journal, `wipsd` 서비스 진단은 system journal에서 확인한다.

## 라이선스와 소스 제공

- 프로젝트 자체 코드는 GNU General Public License version 2만 적용하는 `GPL-2.0-only`로 배포한다.
- `.deb`에는 프로젝트 라이선스 원문과 저작권 정보를 포함한다. 런타임 의존성은 패키지에 복제하지 않고 apt로 설치하므로 각 Debian 의존 패키지가 자신의 저작권·라이선스 고지를 `/usr/share/doc/<package>/copyright`에 제공한다.
- 바이너리 릴리스와 동일한 버전의 완전한 대응 소스, 빌드·설치 스크립트와 인터페이스 정의를 Git 태그 또는 같은 GitHub Release에서 받을 수 있게 한다.
- 제3자 구성 요소는 각각의 라이선스를 유지하며, 릴리스 전에 배포 조건과 고지 의무를 확인한다.

## 릴리스 빌드

Kali Linux의 깨끗한 Git 작업 트리에서 다음 명령을 실행한다.

```bash
python3 cmd/build-release
```

빌더는 `VERSION`과 선택적인 `config/debian/product-revision`을 읽고 `release/<package-version>/`에 `.deb`, 대응 소스 압축 파일, `RELEASE_NOTES.md`와 `SHA256SUMS`를 생성한다. Debian 패키지에는 런타임 코드만 포함하며 의존성은 apt가 `python3-scapy`, `python3-dbus-next`, `python3-tk`, `iw`, `pkexec`, `systemd`, `dbus-user-session`과 `init-system-helpers`로 해결한다.

macOS에서는 `.deb`를 생성하지 않고 다음 명령으로 동일한 package root 조립까지만 검사할 수 있다.

```bash
python3 cmd/build-release --stage-only --allow-dirty --output /tmp/deauth-wips-release
```

공식 릴리스는 dirty tree를 허용하지 않는다. 같은 버전 디렉터리를 의도적으로 다시 만들 때만 `--force`를 사용한다. 아이콘이 준비되면 `assets/deauth-wips.svg`에 두며 빌더가 자동으로 시스템 아이콘 경로에 포함한다.
