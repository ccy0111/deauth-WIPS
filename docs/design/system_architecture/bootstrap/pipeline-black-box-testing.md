# `wipsd` 감시 파이프라인 블랙박스 테스트 명세

## 목적과 범위

이 문서는 Bootstrap이 조립한 `Packet Capture → Detector → Event Handler` 파이프라인을 하나의 실행 프로그램으로 검증하기 위한 입력·출력 관계를 정의한다. 테스트 대상은 실제 `wipsd`와 동일한 조립 경로이며 Desktop App, Notification Bridge 내부 동작, systemd의 재시작 정책과 실제 데스크톱 알림 표시는 범위에서 제외한다.

테스트는 내부 큐, `NormalizedEvent`, `DetectionResult`나 계층별 상태를 직접 관찰하지 않는다. 원시 IEEE 802.11 패킷과 경과 시간, 종료 또는 입력 장치 실패를 제공하고 다음 결과만 관찰한다.

- 공격 기록 디렉터리에 게시된 `AttackRecord` JSON
- 실패 기록 디렉터리에 게시된 `ComponentFailure` JSON
- Notification Bridge socket 경계로 전송된 `NotificationEvent` wire message
- `wipsd` 프로세스의 생존 여부와 exit code

## 테스트 환경과 판정 원칙

- 각 독립 시나리오는 새 `wipsd` 프로세스와 새 캡처 세션에서 시작한다. 시나리오 사이에 큐, 상태와 파일을 재사용하지 않는다.
- 프레임은 소유 장비의 격리망이나 가상 무선 환경에서 입력한다. 결정적 재현을 위해 테스트 패킷 소스를 사용할 수 있지만 원시 패킷 스트림 경계에만 연결하고 Packet Capture의 필터링과 정규화를 우회하지 않는다. 실제 제3자 네트워크로 Deauthentication 프레임을 송신하지 않는다.
- 공격 및 실패 기록 위치는 시나리오별 격리 파일 시스템으로 제공하고, Notification Bridge 경계에는 `JSON + LF + EOF`, 65,536 bytes 상한과 수신 순서를 기록하는 테스트 수신기를 둔다. 실제 Bridge와 D-Bus 변환은 [Bridge 검증 명세](../notification_bridge/testing.md)에서 별도로 확인한다.
- 패킷 입력이 끝난 뒤 마지막 관련 Window가 완료될 때까지 공용 단조 시계를 진행시킨다. Window는 종료 시각과 같은 순간이 아니라 종료 시각을 지난 뒤 확정된다.
- 정상 탐지 시나리오에서 `wipsd`는 계속 실행되어야 한다. 시나리오 종료는 `SIGTERM`으로 요청하며 성공 exit code `0`과 워커 및 캡처 자원의 정리를 확인한다.
- 파일 이름, 캡처 세션 식별자의 구체적인 값, UTC 시각의 구체적인 값은 고정하지 않는다. 레코드 개수, 스키마, 입력과의 대응 관계 및 관찰 순서를 판정한다.
- 각 테스트는 완료된 JSON 파일만 관찰해야 하며 임시 파일이나 내부 로그 출력을 결과로 사용하지 않는다.

## 공통 입력 표기

현재 제품 버전은 [`contracts/params.py`](../../../../src/contracts/params.py)의 `window_size=0.5`, `window_stride=0.25`, `deauth_count_threshold=3`, `burst_gap_seconds=0.1`, `warning_threshold=0.3`, `attack_threshold=0.6`, `attack_count_threshold=1`을 사용한다.

아래 시나리오의 `D(n, bssid, retry)`는 type `0`, subtype `12`인 유효한 Deauthentication 프레임을 뜻한다. `n`은 sequence number이며 별도 표기가 없으면 SA, DA와 BSSID는 같은 유효한 테스트 주소를 사용한다. 모든 시각은 첫 번째로 Detector에 전달된 프레임의 캡처 시각 `t0`에 대한 상대값이다.

- 서로 다른 sequence number의 Deauthentication 프레임 두 건이 `0.1`초 이내에 들어오면 최대 burst 크기는 `2`, 점수는 `2 / 3`이므로 `ATTACK` 후보가 된다.
- Deauthentication 프레임 한 건만 있거나 두 프레임의 간격이 `0.1`초를 초과하면 최대 burst 크기는 `1`, 점수는 `1 / 3`이므로 `WARNING`이 된다.
- 앞선 프레임과 SA, DA, BSSID와 sequence number가 같고 retry인 프레임은 중복 제거되므로 burst 크기를 늘리지 않는다.
- Packet Capture의 운영 필터는 Deauthentication 프레임만 전달하며 특정 BSSID로 입력을 제한하지 않는다.

## 패킷 입력과 Event Handler 반응

| ID | 입력과 시간 조건 | 관찰 가능한 기대 결과 |
|---|---|---|
| BB-P01 | 패킷이 없거나 Beacon, Disassociation 등 Deauthentication이 아닌 프레임만 입력하고 충분히 대기한다. | 공격 기록과 알림이 없고 프로세스는 실행을 계속한다. |
| BB-P02 | `D(1)` 한 건을 `t0`에 입력하고 시계를 `t0 + 0.5`보다 뒤로 진행한다. | 공격 기록과 알림이 없다. 프로세스는 실행을 계속한다. |
| BB-P03 | `D(1, A, false)`를 `t0`, 동일 서명의 `D(1, A, true)`를 `t0 + 0.05`에 입력한다. | retry 프레임이 burst를 증가시키지 않으므로 공격 기록과 알림이 없다. |
| BB-P04 | `D(1)`을 `t0`, `D(2)`를 `t0 + 0.1`보다 뒤이면서 첫 Window 안인 시각에 입력한다. | 두 프레임이 하나의 burst가 아니므로 공격 기록과 알림이 없다. |
| BB-P05 | `D(1)`을 `t0`, `D(2)`를 `t0 + 0.05`에 입력하고 시계를 `t0 + 0.5`보다 뒤로 진행한다. | 공격 기록 하나와 공격 알림 하나가 생성된다. 기록의 `source_id`는 현재 캡처 세션이고 `group_key`는 입력 BSSID다. 프로세스는 실행을 계속한다. |
| BB-P06 | BB-P05와 같은 프레임에서 BSSID 필드를 제공하지 않는다. | 공격 기록 하나와 공격 알림 하나가 생성되고 기록의 `group_key`는 `<missing>`이다. BSSID 유무가 공격 확정을 막지 않는다. |
| BB-P07 | BSSID `A`의 공격을 확정한 뒤 5초가 지나기 전에 BSSID `B`에서 다시 공격 조건을 만족시킨다. | `source_id` 단위의 기존 공격 상태가 유지된다. 두 번째 공격 기록과 알림은 생성되지 않으며 BSSID 변경으로 상태가 분리되지 않는다. |
| BB-P08 | 공격 확정 이후 5초 미만 간격으로 공격 조건을 계속 만족시키고, 최초 알림으로부터 5초 이상 지난 뒤에도 공격 조건을 한 번 더 만족시킨다. | 최초 공격 기록은 한 건만 유지된다. 최초 알림과 5초 이후 반복 알림을 합쳐 공격 알림은 두 건이며 순서대로 전달된다. |
| BB-P09 | 공격을 한 번 확정한 뒤 5초 이상 공격 조건을 만족시키지 않고, 이후 새 Deauthentication burst로 다시 공격 조건을 만족시킨다. | 다음 결과를 수신할 때 앞선 상태가 `NORMAL`로 복귀한 뒤 새 공격으로 전이한다. 공격 기록과 공격 알림이 각각 한 건씩 추가되어 총 두 건이 된다. 입력이 없던 동안 예약 알림은 발생하지 않는다. |

BB-P05부터 BB-P09까지의 공격 알림은 다음 `NotificationEvent`와 일치해야 한다.

```json
{
  "title": "공격이 탐지되었습니다",
  "body": "Deauthentication 공격이 탐지되었습니다. 네트워크 연결 상태를 확인하세요."
}
```

생성된 공격 기록은 [`attack-record.schema.json`](../schemas/attack-record.schema.json)을 만족해야 한다. `occurred_at`은 Event Handler가 공격을 확정한 UTC 시각이며 패킷의 단조 시각과 동일한 값으로 비교하지 않는다.

## 실패와 종료 반응

| ID | 입력과 조건 | 관찰 가능한 기대 결과 |
|---|---|---|
| BB-F01 | 실행 중 캡처 인터페이스가 사라지거나 패킷 소스가 복구 불가능한 읽기 오류를 반환한다. | `source=packet_capture`인 실패 기록 한 건과 감시 중단 알림 한 건이 생성되고 `wipsd`는 실패 exit code `1`로 종료한다. 공격 기록은 추가하지 않는다. |
| BB-S01 | 정상 실행 중 `SIGTERM`을 한 번 이상 전달한다. | 새 기록이나 알림을 만들지 않고 성공 exit code `0`으로 종료한다. 종료 시 미완료 Window는 확정하지 않는다. |

실패 알림은 다음 `NotificationEvent`와 일치해야 한다.

```json
{
  "title": "네트워크 감시가 중단되었습니다",
  "body": "감시 기능에 문제가 발생했습니다. 프로그램 상태를 확인하세요."
}
```

실패 기록은 [`component-failure.schema.json`](../schemas/component-failure.schema.json)을 만족하고 입력 실패의 생산 계층을 올바르게 표시해야 한다. 진단 메시지의 운영체제별 문구 전체는 고정하지 않되 비어 있지 않아야 하며 네트워크 식별자를 그대로 노출하지 않아야 한다.

## 합격 기준

모든 시나리오는 기대한 레코드와 알림의 **정확한 개수**, 스키마와 의미, 프로세스 상태 및 exit code를 만족해야 한다. 기대하지 않은 추가 기록이나 알림, 처리되지 않은 임시 파일, 살아 있는 워커 또는 캡처 자원이 남으면 실패다. 시나리오의 판정은 내부 구현 호출 횟수나 큐 내용이 아니라 위 외부 출력만으로 이루어진다.
