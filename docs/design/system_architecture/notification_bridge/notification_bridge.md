# Notification Bridge 기능 명세

## 역할과 아키텍처 결정

Notification Bridge는 시스템 데몬인 `wipsd`와 로그인한 사용자의 D-Bus session bus 사이를 연결하는 사용자 세션용 인프라 어댑터다. Event Handler가 확정한 `NotificationEvent`를 Unix domain socket으로 받아 [Freedesktop Desktop Notifications](https://specifications.freedesktop.org/notification/latest-single/)의 `org.freedesktop.Notifications.Notify` 호출로 변환한다.

Bridge는 화면을 직접 그리거나 Freedesktop 알림 서버를 구현하지 않는다. 실제 팝업 표시, 배치와 수명 관리는 GNOME, KDE 등 데스크톱 환경의 알림 서비스가 담당한다.

Notification Bridge를 Event Handler 내부에 포함하지 않는다. `wipsd`는 시스템 서비스이고 알림 서비스는 로그인한 사용자의 session bus에 속하므로 실행 권한과 생명주기가 다르다. 두 영역을 분리해 다음 책임을 유지한다.

- Event Handler는 공격 및 실패 판단, 기록, 알림 내용과 알림 시점을 결정한다.
- Notification Client는 `NotificationEvent`를 사용자 세션 경계로 전송한다.
- Notification Bridge는 전송 형식을 검증하고 사용자 session bus의 `Notify` 메서드를 호출한다.
- 데스크톱 알림 서비스는 사용자에게 실제 알림을 표시한다.

## 실행 경계와 생명주기

- Bridge는 `wipsd`나 Desktop App에 포함되지 않는 별도 사용자 프로세스다.
- 현재 로그인한 사용자의 systemd user service가 로그인 시 시작하고 로그아웃 시 종료한다. Desktop App을 닫아도 Bridge는 실행을 유지한다.
- `wipsd`의 시작, 정상 종료 또는 실패 종료는 Bridge를 시작하거나 종료시키지 않는다. `wipsd`가 보낸 마지막 이벤트를 처리한 뒤에는 다음 연결을 기다리는 유휴 상태로 남는다.
- Event Handler는 Bridge의 생존 상태를 감시하지 않는다. socket 연결 실패는 해당 알림의 전달 실패로만 처리하며 공격 탐지와 기록을 계속한다.
- Bridge는 실행 사용자의 UID를 운영체제에서 읽으며 다른 사용자의 UID를 실행 인자로 받지 않는다.
- 한 사용자 세션에는 Bridge 인스턴스 하나와 알림 socket 하나만 존재한다.
- `SIGINT` 또는 `SIGTERM`을 받으면 새 연결 수락을 중단하고 사용 중인 socket을 닫은 뒤 자신이 생성한 socket 파일을 제거한다.
- 로그인 세션이나 Freedesktop 알림 서비스가 없을 때 Bridge를 대신해 `wipsd`가 session bus에 직접 접속하지 않는다.

## 입력

Event Handler의 `NotificationClient`가 다음 경로로 전송하는 `NotificationEvent` wire message 한 건을 입력으로 받는다.

```text
/run/user/{uid}/deauth-wips/notification.sock
```

- `{uid}`는 Bridge 프로세스 자신의 UID다.
- 전송은 Unix stream socket을 사용한다.
- 연결 한 번에 UTF-8 JSON 객체 한 건과 마지막 줄바꿈 문자 하나를 전송한 뒤 송신 측이 연결을 종료한다.
- 전체 메시지 크기는 줄바꿈을 포함해 최대 65,536 bytes다.
- JSON 객체는 [`notification-event.schema.json`](../schemas/notification-event.schema.json)을 만족해야 하며 알 수 없는 필드를 허용하지 않는다.
- Event Handler는 `contracts.encode_notification_event()`, Bridge는 `contracts.decode_notification_event()`를 사용한다. 두 함수는 framing 전후의 compact JSON 문자열만 담당하고 UTF-8 인코딩, LF 구분과 크기 제한은 전송 계층이 담당한다.
- Bridge는 연결 종료인 EOF까지 입력을 수신한 뒤 전체 입력이 정확히 `UTF-8 JSON 객체 + LF 한 바이트`인지 검증한다. LF가 없거나, LF가 둘 이상이거나, 마지막 LF 뒤에 데이터가 있으면 연결 전체를 폐기한다.
- 크기 초과를 판정하기 위해 최대 65,537 bytes까지만 읽는다. 65,537번째 byte를 수신하면 나머지 입력을 기다리지 않고 연결을 닫아 해당 입력을 폐기한다.
- 현재 프로토콜은 단방향 전송이다. Bridge는 성공 응답이나 알림 표시 확인을 Event Handler에 반환하지 않는다.

## 출력

유효한 이벤트 한 건마다 사용자 session bus에서 다음 D-Bus 메서드를 한 번 호출한다.

```text
service:   org.freedesktop.Notifications
path:      /org/freedesktop/Notifications
interface: org.freedesktop.Notifications
method:    Notify
```

인자 매핑은 다음과 같다.

| `Notify` 인자 | 값 |
|---|---|
| `app_name` | `Deauth WIPS` |
| `replaces_id` | `0` |
| `app_icon` | 빈 문자열 |
| `summary` | `NotificationEvent.title` |
| `body` | `NotificationEvent.body` |
| `actions` | 빈 배열 |
| `hints` | 빈 사전 |
| `expire_timeout` | `-1` |

Bridge는 수신 순서대로 `Notify`를 호출한다. 반환된 알림 ID는 저장하거나 후속 알림의 `replaces_id`로 사용하지 않는다.

## D-Bus 구현 선택

Bridge의 D-Bus 클라이언트는 순수 Python 구현인 `dbus-next`의 asyncio API를 사용한다. 별도의 `gdbus` 또는 `dbus-send` subprocess를 실행하지 않고, Bridge 프로세스가 상속한 `DBUS_SESSION_BUS_ADDRESS`로 현재 사용자의 session bus에 연결한다.

- 의존성: `dbus-next>=0.2.3,<0.3`
- 클라이언트: `dbus_next.aio.MessageBus`
- bus 종류: session bus
- `Notify` 입력 signature: `susssasa{sv}i`
- 반환 signature: `u`

D-Bus 연결 또는 호출 구현은 Bridge 내부 어댑터로 캡슐화해 socket 수신 및 JSON 검증 코드가 특정 D-Bus 객체에 직접 의존하지 않도록 한다.

### 공개 구현 재사용 판단

- [`systembus-notify`](https://github.com/rfjakob/systembus-notify)는 system bus의 신호를 각 사용자 session bus의 알림으로 전달하므로 아키텍처 참고 구현으로 사용한다. 다만 현재 제품의 단일 대상 UID, `NotificationEvent` JSON 계약, Unix socket 자격 증명 검증을 제공하지 않고 C 및 `libsystemd` 기반의 별도 프로토콜을 사용하므로 제품 의존성이나 실행 구성 요소로 채택하지 않는다.
- [`system-notification`](https://github.com/xundeenergie/system-notification)도 사용자 세션 listener를 두는 유사 구현이지만 모든 그래픽 세션으로 전달하는 system bus 프로토콜을 사용하므로 채택하지 않는다.
- `libnotify`와 `notify-send`는 이미 사용자 session bus 안에 있는 클라이언트가 알림을 요청하는 도구다. 시스템 데몬과 사용자 세션 사이의 대상 선택 및 권한 경계를 대신하지 않으므로 Bridge 대체물이 아니다.

외부 완성형 Bridge를 설치하거나 fork하지 않고 `dbus-next`의 공개 D-Bus 클라이언트 기능만 재사용한다. WIPS 고유 코드는 socket 수신, `NotificationEvent` 검증과 D-Bus 인자 매핑으로 제한한다.

## Timeout 계약

Timeout은 정상적인 유휴 상태가 아니라 특정 I/O 작업이 완료되지 않아 다음 이벤트나 종료 요청을 처리할 수 없는 상황을 제한한다. 값은 제품 버전에 고정하며 실행 인자로 받지 않는다.

| 작업 | 제한 | timeout 시 처리 |
|---|---:|---|
| Event Handler의 socket 연결 및 전송 | `1.0`초 | `NotificationDeliveryError`로 변환하고 해당 알림을 폐기한다. 탐지와 기록은 계속한다. |
| 기존 socket 활성 여부 확인 | `0.2`초 | 연결 성공이면 이미 실행 중인 Bridge로 판단하고 시작을 중단한다. 연결 거부만 stale 후보로 취급한다. |
| Bridge의 연결당 전체 메시지 읽기 | `1.0`초 | 연결 수락부터 EOF까지의 총 제한시간이다. 시간 안에 완전한 입력을 받지 못하면 연결을 닫고 해당 입력을 폐기한다. |
| session bus 연결 | `2.0`초 | 해당 알림을 폐기하고 D-Bus 연결을 초기화한다. 다음 이벤트에서 새로 연결한다. |
| D-Bus `Notify` 호출 | `2.0`초 | 해당 알림을 폐기하고 D-Bus 연결을 초기화한다. 다음 이벤트에서 새로 연결한다. |
| 종료 중 진행 작업 정리 | 최대 `2.0`초 | 남은 연결과 D-Bus 호출을 취소하고 socket을 정리한 뒤 종료한다. |

Bridge 자체에는 유휴 timeout을 두지 않는다. 입력이 없어도 사용자 로그인 세션이 유지되는 동안 정상 실행 상태로 다음 연결을 기다린다. 연결 수락과 메시지 처리는 한 번에 하나씩 수행해 Event Handler가 전송한 순서를 유지하며, 읽기 timeout으로 불완전한 클라이언트가 뒤의 알림을 무기한 막지 못하게 한다.

## 폴백 계약

- D-Bus 호출에 실패했을 때 `notify-send`, 다른 사용자의 session bus, 시스템 bus 또는 직접 화면 출력으로 우회하지 않는다. 이 경로들도 동일한 사용자 세션 상태에 의존하거나 현재 보안 경계를 변경하기 때문이다.
- 실시간 알림의 폴백은 Event Handler가 이미 생성한 영속 기록이다. 공격은 `AttackRecord`, 감시 실패는 `ComponentFailure` 기록으로 남으며 Desktop App 또는 개발자가 나중에 확인할 수 있다.
- Bridge와 Event Handler는 전달 실패 알림을 별도로 생성하지 않는다. 알림 실패를 다시 알림으로 보고하면 재귀적인 실패 경로가 생기기 때문이다.
- 전송에 실패한 `NotificationEvent`는 메모리나 디스크에 보관하지 않고 재시도하지 않는다. 다음에 새 이벤트가 들어오면 정상 전달을 다시 시도한다.
- Bridge의 오류 원인은 표준 오류에 기록해 systemd user journal에서 확인할 수 있게 한다. 이 진단에는 처리 단계와 오류 종류만 포함하며 원본 JSON, 알림 제목·본문과 네트워크 식별자를 기록하지 않는다.
- 이 진단 로그는 Event Handler가 생성하는 `AttackRecord` 또는 `ComponentFailure` 영속 기록과 별개다. Bridge는 공격이나 구성 요소 실패를 다시 판정하거나 해당 기록 파일을 생성하지 않는다.

## 종료와 exit code 계약

| 조건 | 처리 | exit code |
|---|---|---:|
| `SIGINT`, `SIGTERM` 또는 사용자 세션의 정상적인 service stop | 새 연결을 중단하고 진행 작업을 최대 2초 정리한 뒤 자신이 생성한 socket을 제거한다. | `0` |
| 개별 입력 오류, 읽기 timeout, D-Bus 연결·호출 오류 | 해당 연결 또는 알림만 폐기하고 계속 실행한다. | 종료하지 않음 |
| 안전하지 않은 기존 socket 경로, 런타임 디렉터리 또는 socket 생성 실패 | 다른 경로를 덮어쓰지 않고 시작을 중단한다. | `1` |
| accept loop, signal 처리 또는 내부 상태의 복구 불가능한 오류 | socket과 D-Bus 연결을 정리하고 실패를 표준 오류에 기록한다. | `1` |

Bridge는 `wipsd`의 exit code를 감시하거나 그대로 따라 종료하지 않는다. systemd user service는 Bridge의 exit code `1`을 `Restart=on-failure`로 복구하고, 정상적인 세션 종료에서 받은 service stop은 재시작하지 않는다. 재시작 뒤에도 `NotificationEvent`를 복원하거나 재생하지 않는다.

## systemd user service 계약

### 구현 진입점

- 구현 패키지는 `src/notification_bridge/`, foreground 실행 진입점은 `cmd/notification-bridge`다.
- Linux의 로그인한 사용자로 `python3 cmd/notification-bridge`를 실행한다. UID, socket 경로와 timeout을 CLI 인자로 받지 않으며 `--help`만 제공한다.
- 공개 함수 `notification_bridge.run() -> int`는 메인 스레드에서 호출하며 정상 종료 `0`, 시작 또는 복구 불가능한 오류 `1`을 반환한다.
- `NotificationBridge` 내부 런타임은 후속 격리 테스트를 위해 임시 socket 경로와 `notify(NotificationEvent)`/`close()` 어댑터를 주입할 수 있다. 제품 진입점은 공개 계약의 socket 경로와 실제 D-Bus 어댑터를 사용한다.
- user unit 템플릿은 `config/deauth-wips-notification-bridge.service`다. 설치 경로에 맞게 `ExecStart`를 지정하고 저장소의 `src/`, `cmd/` 상대 구조를 유지한다.
- 동시 시작 시 bind와 listen 사이의 socket을 stale 상태로 오인하지 않도록 검증한 런타임 디렉터리에 비차단 잠금을 유지한다. 잠금 획득 실패는 기존 인스턴스에 영향을 주지 않고 exit code `1`로 처리한다.

제품 환경의 Bridge는 다음 정책을 갖는 user unit으로 실행한다. user unit이므로 `User=`를 지정하지 않으며 로그인한 사용자 자격 증명과 `DBUS_SESSION_BUS_ADDRESS`를 그대로 사용한다.

```ini
[Unit]
Description=Deauth WIPS Notification Bridge
StartLimitIntervalSec=60s
StartLimitBurst=5

[Service]
Type=exec
ExecStart=<설치된 Notification Bridge 실행 진입점>
Restart=on-failure
RestartSec=1s
TimeoutStopSec=3s
RuntimeDirectory=deauth-wips
RuntimeDirectoryMode=0700
UMask=0077
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=default.target
```

- unit 이름은 `deauth-wips-notification-bridge.service`로 고정한다.
- 구현 이후 `ExecStart`에는 저장소의 Bridge 진입점을 설치한 절대 경로를 기록한다. shell wrapper나 `notify-send`를 경유하지 않는다.
- `default.target` 활성화로 사용자 로그인 세션에서 시작하고 사용자 manager가 정지할 때 함께 정지한다.
- exit code `1`은 1초 뒤 재시작하되 60초 동안 시작 시도 5회를 넘으면 systemd의 시작 제한에 맡긴다.
- 정상적인 service stop은 `Restart=on-failure`의 재시작 대상이 아니다.
- 종료 정리의 내부 제한은 2초이고 unit의 `TimeoutStopSec=3s`는 그 뒤 1초의 여유를 제공한다.
- 표준 출력과 표준 오류만 user journal로 전달하며 별도 Bridge 로그 파일을 만들지 않는다.
- production에서는 systemd가 `%t/deauth-wips` 런타임 디렉터리를 mode `0700`으로 생성하고 제거한다. foreground 디버그 실행에서는 Bridge가 동일한 경로와 mode를 검증한 뒤 없을 때만 생성한다.

## Socket 소유권과 접근 제어

- `/run/user/{uid}/deauth-wips/`의 소유자는 Bridge UID이며 mode는 `0700`이다.
- 런타임 경로가 이미 존재하면 `lstat`으로 심볼릭 링크가 아닌 실제 디렉터리인지, Bridge의 유효 UID가 소유하는지, mode가 정확히 `0700`인지 확인한다. 하나라도 만족하지 않으면 기존 경로의 소유권·권한·내용을 변경하지 않고 exit code `1`로 종료한다.
- 런타임 경로가 없을 때만 mode `0700`으로 생성한다. 생성 직후에도 소유자와 mode를 다시 확인하며 계약과 다르면 안전하게 정리할 수 있는 자신이 만든 빈 디렉터리만 제거하고 exit code `1`로 종료한다.
- `notification.sock`의 소유자는 Bridge UID이며 mode는 `0600`이다. Bridge는 bind 이후 mode를 확인하고 다르면 `0600`으로 제한한 뒤 연결을 수락한다.
- 각 연결은 payload를 읽기 전에 Linux `SO_PEERCRED`로 peer UID를 확인한다. UID가 Bridge 자신의 UID 또는 `0`일 때만 입력을 읽고, 그 밖의 연결은 즉시 닫는다.
- UID `0` 허용은 특정 PID나 실행 파일 이름의 `wipsd`만 신뢰한다는 뜻이 아니라 시스템의 모든 root 프로세스를 같은 신뢰 경계로 본다는 의미다. PID 및 `/proc` 실행 경로 검사는 경합 가능성이 있으므로 인증 수단으로 사용하지 않는다.
- 별도 서비스 계정을 도입할 경우 허용 UID와 socket 접근 정책을 설치 명세와 함께 새 제품 버전에서 변경한다.

### 기존 socket과 단일 인스턴스

시작 시 `notification.sock`이 없으면 새 socket을 bind한다. 경로가 존재하면 다음 절차를 순서대로 수행한다.

1. `lstat` 결과가 심볼릭 링크이거나 Unix socket이 아니거나 Bridge UID 소유가 아니면 경로를 변경하지 않고 exit code `1`로 종료한다.
2. 최대 `0.2`초 동안 기존 socket에 연결을 시도한다. 연결에 성공하면 같은 사용자 세션의 Bridge가 이미 실행 중인 것으로 판단하고 기존 socket을 유지한 채 exit code `1`로 종료한다.
3. 연결 결과가 `ECONNREFUSED`이면 stale 후보로 판단한다. `ENOENT`이면 다른 프로세스가 이미 정리한 것으로 보고 새 bind 단계로 돌아간다. 그 밖의 오류는 안전 여부를 추론하지 않고 exit code `1`로 종료한다.
4. stale 후보를 제거하기 직전에 다시 `lstat`하고 최초 검사와 `(st_dev, st_ino)`, 파일 종류와 소유자가 모두 같을 때만 unlink한다. 하나라도 달라졌으면 경로를 변경하지 않고 exit code `1`로 종료한다.
5. 제거 뒤 새 socket을 bind하고 mode `0600`을 적용한다.

Bridge는 정상 및 실패 종료 시 자신이 성공적으로 bind한 socket만 제거한다. 시작 전에 존재했던 경로나 다른 인스턴스가 교체한 socket은 제거하지 않는다.

## 오류 처리

- 크기 제한 초과, UTF-8 오류, 줄바꿈 없는 메시지, JSON 구문 오류 또는 스키마 위반 입력은 폐기하고 D-Bus를 호출하지 않는다.
- 잘못된 한 연결은 Bridge 프로세스를 종료하지 않으며 이후 연결을 계속 수신한다.
- session bus 연결 또는 `Notify` 호출 실패는 사용자 세션 진단 로그에 남기고 해당 알림을 폐기한다. 다음 이벤트에서는 다시 전달을 시도한다.
- Bridge는 알림을 디스크에 저장하거나 재전송 큐를 운영하지 않는다.
- Bridge가 실행 중이 아니거나 socket 전송이 실패해도 Event Handler가 이미 생성한 공격 및 실패 기록은 유지된다. 알림 전달 실패는 `wipsd` 감시 중단 사유가 아니다.

세부 상호작용 계약은 [`interaction-schema.json`](interaction-schema.json)에서 정의한다.
구현 검증 시나리오는 [`testing.md`](testing.md)에서 정의한다.
