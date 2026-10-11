# Notification Bridge 검증 요구사항

## 범위와 원칙

Notification Bridge 검증은 Event Handler의 공격 판정이나 Linux 데스크톱의 실제 UI 배치를 다시 검사하지 않는다. Unix socket에서 받은 wire message가 공개 계약에 따라 검증되고 정확한 D-Bus `Notify` 호출로 변환되는지, 개별 오류가 격리되는지, 프로세스와 socket이 명세대로 종료되는지를 확인한다.

- 플랫폼 독립 계약 검사는 socket을 열지 않고 공개 codec, JSON Schema, wire 크기와 D-Bus 메시지 signature·인자 매핑을 확인한다.
- Linux 격리 컴포넌트 테스트는 임시 런타임 디렉터리와 주입한 가짜 `NotificationSink`를 사용해 socket 입력, 실제 `SO_PEERCRED`, 순서와 오류 격리를 확인한다. `/run/user`, 실제 session bus와 저장소 밖의 경로를 변경하지 않는다.
- Linux 프로세스 블랙박스 테스트는 private session bus와 [`fake_dbus_notification_service`](../../tools/fake_dbus_notification_service/README.md)를 사용해 실제 `dbus-next` 호출, 응답 지연, D-Bus 오류와 연결 종료를 검증한다. 합성 title과 body만 사용한다.
- 최종 Linux 사용자 세션 통합 테스트만 systemd user service와 실제 Freedesktop 알림 서비스를 사용한다.
- 내부 클래스나 asyncio task 개수가 아니라 D-Bus 호출, socket 상태, journal 진단, 생존 상태와 exit code를 판정한다.
- 격리 컴포넌트 테스트는 시나리오마다 새 Bridge 인스턴스와 임시 socket 경로를 사용한다.
- `cmd/notification-bridge` 프로세스 테스트는 전용 Kali 테스트 사용자 세션에서 수행하고, 해당 사용자의 실제 Bridge unit이 중지된 것을 확인한 뒤 제품 경로 `/run/user/{uid}/deauth-wips/notification.sock`을 사용한다. 운영 로그인 사용자의 socket은 건드리지 않는다.

## Wire message와 순서

| ID | 입력 | 기대 결과 |
|---|---|---|
| NB-W01 | 유효한 `NotificationEvent` compact JSON과 LF를 한 번에 전송하고 연결 종료 | EOF까지 검증한 뒤 `Notify`가 정확히 한 번 호출되고 title과 body가 각각 summary와 body에 매핑된다. |
| NB-W02 | 같은 유효 메시지를 여러 조각으로 나누어 1초 안에 전송하고 연결 종료 | 조각을 모두 결합해 `Notify`를 한 번 호출한다. |
| NB-W03 | 유효한 메시지 여러 건을 각각 별도 연결로 전송·종료 | `Notify` 호출 순서가 연결 수신 순서와 같다. |
| NB-W04 | LF 포함 정확히 65,536 bytes인 유효 메시지를 전송하고 연결 종료 | 메시지를 한 건으로 수용한다. |
| NB-W05 | LF 포함 65,537 bytes 이상인 메시지 | 연결을 닫고 D-Bus를 호출하지 않으며 Bridge는 계속 실행한다. |
| NB-W06 | 연결 후 LF 또는 EOF 없이 연결 수락 시점부터 1초 이상 유지 | 전체 읽기 timeout으로 연결을 닫고 D-Bus를 호출하지 않으며 다음 연결을 처리한다. |
| NB-W07 | 잘못된 UTF-8, JSON 구문 오류, 배열, 필드 누락 또는 추가 필드 | 입력을 폐기하고 D-Bus를 호출하지 않으며 다음 연결을 처리한다. |
| NB-W08 | 한 연결에서 첫 LF 뒤에 추가 데이터 또는 두 번째 JSON 전송 | 연결 전체를 계약 위반으로 폐기하고 D-Bus를 호출하지 않는다. |
| NB-W09 | JSON과 LF를 보낸 뒤 EOF 없이 연결을 유지 | D-Bus를 먼저 호출하지 않고 전체 읽기 timeout 뒤 입력을 폐기한다. |
| NB-W10 | 65,537번째 byte를 수신 | 이후 EOF나 추가 입력을 기다리지 않고 즉시 크기 초과로 폐기한다. |

## D-Bus 변환과 폴백

| ID | 조건 | 기대 결과 |
|---|---|---|
| NB-D01 | private session bus의 fake 알림 서비스가 정상 응답 | 기록된 service, path, interface, `Notify` signature와 모든 인자가 기능 명세의 매핑과 일치한다. 반환 알림 ID는 저장하지 않는다. |
| NB-D02 | session bus 연결이 2초 안에 끝나지 않음 | 해당 이벤트를 폐기하고 연결을 초기화하며 Bridge는 계속 실행한다. |
| NB-D03 | fake 알림 서비스가 `Notify` 응답을 2초 넘게 지연하거나 D-Bus 오류를 반환 | 해당 이벤트를 폐기하고 연결을 초기화하며 Bridge는 계속 실행한다. |
| NB-D04 | NB-D02 또는 NB-D03 뒤에 새 정상 이벤트 수신 | session bus에 새로 연결해 알림 전달을 다시 시도한다. |
| NB-D05 | fake 알림 서비스가 응답 전에 연결 종료 | 해당 이벤트를 폐기하고 연결을 초기화하며 다음 이벤트에서 새 연결을 시도한다. |
| NB-D06 | D-Bus 실패 발생 | `notify-send` subprocess, 다른 session bus, system bus 전송이나 재전송 파일을 만들지 않는다. |

NB-D01, NB-D03, NB-D04와 NB-D05는 fake 알림 서비스의 `success`, `delay`/`error`, 재시작, `disconnect` 모드를 사용한다. NB-D02의 연결·인증 단계 정지는 D-Bus 메서드 서비스가 아니라 연결만 수락하고 인증 응답을 보내지 않는 Unix socket 테스트 대역으로 만든다.

## 접근 제어와 단일 인스턴스

| ID | 조건 | 기대 결과 |
|---|---|---|
| NB-S01 | Bridge UID 또는 UID `0` 연결 | payload 읽기를 허용한다. |
| NB-S02 | 그 밖의 UID 연결 | payload를 읽기 전에 연결을 닫고 Bridge는 계속 실행한다. |
| NB-S03 | 새로 생성된 런타임 디렉터리와 socket | 각각 mode `0700`, `0600`이고 Bridge UID 소유다. |
| NB-S04 | 기존 socket에 0.2초 안에 연결 성공 | 기존 경로를 제거하지 않고 새 프로세스가 exit code `1`로 종료한다. |
| NB-S05 | 같은 소유자의 기존 Unix socket이 `ECONNREFUSED`이고 재검사 identity가 동일 | stale socket만 제거하고 새 socket을 bind한다. |
| NB-S06 | 기존 경로가 심볼릭 링크, 일반 파일, 다른 사용자 소유이거나 재검사 identity가 바뀜 | 경로를 변경하지 않고 exit code `1`로 종료한다. |
| NB-S07 | 기존 런타임 경로가 심볼릭 링크, 디렉터리가 아님, 다른 사용자 소유 또는 mode가 `0700`이 아님 | 기존 경로를 chmod, chown, unlink하지 않고 exit code `1`로 종료한다. |
| NB-S08 | 런타임 경로가 없음 | mode `0700`으로 생성하고 소유자와 mode를 재검증한 뒤 socket을 생성한다. |

## 종료와 service 복구

| ID | 조건 | 기대 결과 |
|---|---|---|
| NB-L01 | 유휴 상태에서 `SIGINT` 또는 `SIGTERM` | socket을 제거하고 2초 이내에 exit code `0`으로 종료한다. |
| NB-L02 | 읽기 또는 D-Bus 호출 중 종료 신호 | 새 연결을 중단하고 진행 작업을 취소해 최대 2초 안에 socket을 제거하고 exit code `0`으로 종료한다. |
| NB-L03 | 종료 신호가 반복됨 | 정리와 socket 제거가 중복 실패하지 않고 exit code `0`을 유지한다. |
| NB-L04 | bind 또는 복구 불가능한 accept loop 오류 | 진단을 표준 오류에 기록하고 socket을 정리한 뒤 exit code `1`로 종료한다. |
| NB-L05 | systemd user service가 exit code `1`을 관찰 | 1초 뒤 재시작하며 60초 안에 시작 실패 5회를 넘으면 시작 제한이 적용된다. |
| NB-L06 | 정상적인 user service stop | `Restart=on-failure`가 Bridge를 다시 시작하지 않는다. |

## Linux 사용자 세션 통합 검증

실제 Linux 데스크톱 환경에서는 다음 항목을 별도로 확인한다.

1. `default.target` 활성화 시 `deauth-wips-notification-bridge.service`가 사용자의 자격 증명과 session bus 환경으로 시작한다.
2. 실제 Event Handler client의 `JSON + LF + EOF` 한 건이 현재 사용자의 `org.freedesktop.Notifications.Notify` 호출 한 번으로 이어진다.
3. Bridge 표준 출력과 표준 오류가 user journal에 기록되고 별도 로그 파일은 생성되지 않는다.
4. 사용자 로그아웃 또는 service stop에서 socket과 `%t/deauth-wips` 런타임 디렉터리가 남지 않는다.
5. 진단 로그에 원본 JSON, 알림 title·body 또는 추가 네트워크 식별자를 기록하지 않는다.

## 진단 로그 검증

- 잘못된 입력, D-Bus 연결 실패, `Notify` 실패와 복구 불가능한 내부 오류에서는 처리 단계와 오류 종류를 표준 오류에 남긴다.
- 진단 출력에는 원본 JSON, `NotificationEvent.title`, `NotificationEvent.body` 또는 네트워크 식별자를 포함하지 않는다.
- Bridge는 진단 과정에서 `AttackRecord`나 `ComponentFailure` 파일을 생성하지 않는다. 해당 영속 기록은 Event Handler의 책임이다.

## Kali Linux 블랙박스 검증 결과

Kali 2026.3, Python 3.14.7, dbus-next 0.2.3, dbus-daemon 1.16.2 환경에서 수행한 결과다. `BLOCKED`는 구현 실패가 아니라 별도 UID, root 자격 증명 또는 전용 systemd user session을 확보하지 못해 해당 조건을 실행하지 못한 상태를 뜻한다.

| Case | Status | Evidence |
|---|---|---|
| NB-W01 | PASS | One exact title/body delivery after EOF. |
| NB-W02 | PASS | Three fragments combined; no delivery before EOF. |
| NB-W03 | PASS | Five connections delivered in order. |
| NB-W04 | PASS | Exactly 65,536 bytes accepted. |
| NB-W05 | PASS | 65,537 bytes rejected; next event accepted. |
| NB-W06 | PASS | Incomplete input closed after 1.003s; recovery succeeded. |
| NB-W07 | PASS | Seven invalid-input variants rejected; recovery succeeded. |
| NB-W08 | PASS | Trailing data, second JSON, and extra LF rejected. |
| NB-W09 | PASS | JSON+LF without EOF discarded after 1.002s. |
| NB-W10 | PASS | Byte 65,537 triggered rejection without waiting for EOF. |
| NB-D01 | PASS | Bus monitor verified headers/signature; fake verified all eight arguments. |
| NB-D02 | PASS | Authentication stalled for 2.009s; next event opened a fresh connection. |
| NB-D03 | PASS | Delayed reply and D-Bus error isolated; runtime survived. |
| NB-D04 | PASS | Delivery recovered after delay/error; no old event replayed. |
| NB-D05 | PASS | Disconnect isolated; delivery recovered after fake-service restart. |
| NB-D06 | PASS | Python I/O audit observed no subprocess, file writes, alternate bus, or retry. |
| NB-S01 | BLOCKED | Same UID passed; UID 0 unavailable. |
| NB-S02 | BLOCKED | Another UID unavailable; credentials were not mocked. |
| NB-S03 | PASS | Directory/socket permissions were 0700/0600 with correct owner. |
| NB-S04 | PASS | Active socket preserved; second runtime exited 1. |
| NB-S05 | PASS | Stale owned socket replaced; valid event delivered. |
| NB-S06 | BLOCKED | Symlink/file checks passed; other-owner and controlled identity-race checks unavailable. |
| NB-S07 | BLOCKED | Symlink/file/0755 checks passed; other-owner check unavailable. |
| NB-S08 | PASS | Missing directory created as 0700; delivery succeeded. |
| NB-L01 | PASS | SIGINT/SIGTERM exited 0 and removed socket within 0.033s. |
| NB-L02 | PASS | Shutdown during read/real delayed D-Bus call completed within 0.017s. |
| NB-L03 | PASS | Repeated signals exited 0 and removed socket. |
| NB-L04 | PASS | Real bind failure produced diagnostic, exit 1, and no socket. |
| NB-L05 | BLOCKED | Dedicated systemd test-user session unavailable. |
| NB-L06 | BLOCKED | Dedicated test-user service unavailable. |

핵심 wire protocol, D-Bus 변환·오류 격리·복구와 직접 실행 프로세스의 종료 계약에서는 실패가 없었다. 권한 경계와 systemd user service의 보류 항목은 전용 테스트 사용자 환경에서 추가 검증해야 한다.
