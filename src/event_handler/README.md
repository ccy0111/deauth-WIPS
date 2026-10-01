# Event Handler

Event Handler는 Detector의 탐지 결과와 Packet Capture 또는 Detector의 치명적인 실패를 받아 공격 기록, 실패 기록, 사용자 알림과 감시 종료 요청으로 변환하는 구성 요소다.

Event Handler는 패킷을 직접 수집하거나 Deauthentication 공격 점수를 계산하지 않는다. 입력과 출력 데이터는 `contracts` 패키지에서 제공하는 공용 모델을 사용한다.

## 1. 역할

Event Handler의 역할은 다음과 같다.

- `DetectionResult`에서 `ATTACK` 후보를 처리한다.
- 최근 1초 동안 발생한 `ATTACK` 후보 수를 집계한다.
- 공격 확정 기준을 만족하면 `AttackRecord`를 생성한다.
- 공격과 구성요소 실패를 독립된 JSON 파일로 기록한다.
- 공격 탐지와 감시 중단을 `NotificationEvent`로 변환한다.
- Notification Bridge에 알림을 전달한다.
- `ComponentFailure` 처리 후 `wipsd` 종료를 요청한다.
- 같은 공격이 지속될 때 과도한 반복 알림을 억제한다.

Event Handler가 담당하지 않는 기능은 다음과 같다.

- 무선 패킷 캡처
- 원시 패킷 정규화
- 시간 Window 생성
- Deauthentication burst 계산
- 탐지 점수 계산
- `NORMAL`, `WARNING`, `ATTACK` 상태 판정
- Linux 데스크톱 알림의 실제 표시
- 전체 데몬의 시작과 구성요소 조립

## 2. 입력

Event Handler는 `contracts` 패키지의 다음 객체를 입력으로 받는다.

### `DetectionResult`

Detector가 완료된 Window와 탐지 그룹에 대해 생성한 판정 결과다.

Event Handler에서 사용하는 주요 필드는 다음과 같다.

| 필드 | 용도 |
|---|---|
| `source_id` | 패킷 캡처 세션과 공격 상태 구분 |
| `window_start` | 탐지 Window 시작 시각 |
| `window_end` | 공격 후보 집계와 재알림 시간 계산 |
| `group_key` | 공격이 탐지된 BSSID 그룹 |
| `state` | `NORMAL`, `WARNING`, `ATTACK` 분기 |
| `score` | Detector가 계산한 공격 점수 |
| `evidence` | Detector가 생성한 판정 근거 |

`window_start`와 `window_end`는 실제 UTC 날짜·시각이 아니라 Packet Capture와 Detector가 공유하는 단조 증가 시계 값이다.

### `ComponentFailure`

Packet Capture 또는 Detector가 감시를 더 이상 지속할 수 없을 때 생성하는 치명적 실패 정보다.

| 필드 | 용도 |
|---|---|
| `source` | 실패한 구성요소 |
| `occurred_at` | 실패 발생 UTC 시각 |
| `diagnostic_message` | 개발자 진단용 오류 메시지 |

`ComponentFailure`는 패킷이 잠시 관찰되지 않는 상황이 아니라 감시 기능을 더 이상 지속할 수 없는 상황을 의미한다.

## 3. 출력

Event Handler는 다음 결과를 생성한다.

| 출력 | 소비자 |
|---|---|
| `AttackRecord` JSON 파일 | Desktop App |
| `ComponentFailure` JSON 파일 | 개발자 |
| `NotificationEvent` | Notification Bridge |
| `shutdown_event` | Bootstrap 또는 `wipsd` 실행 영역 |

## 4. 처리 흐름

### 공격 처리

```text
DetectionResult 수신
→ 상태 확인
→ ATTACK 후보를 최근 1초 상태에 등록
→ attack_count_threshold 확인
→ 최초 공격 확정 여부 판단
→ 최초 확정이면 AttackRecord 기록
→ 알림 가능 시점이면 NotificationEvent 전송
```

### 실패 처리

```text
ComponentFailure 수신
→ 실패 JSON 파일 기록 시도
→ 감시 중단 NotificationEvent 전송 시도
→ 기록 또는 알림 성공 여부와 관계없이 shutdown_event 설정
```

## 5. 상태별 처리

| 상태 | 처리 |
|---|---|
| `NORMAL` | 해당 `source_id`의 공격 상태를 종료한다. |
| `WARNING` | 공격 후보로 집계하지 않으며 기존 공격 상태를 즉시 종료하지 않는다. |
| `ATTACK` | 실제 공격 확정을 위한 후보로 집계한다. |
| `ComponentFailure` | 실패 기록과 알림을 시도한 후 감시 종료를 요청한다. |

현재 구현에서는 `source_id`를 기준으로 공격 상태를 관리한다.

여러 BSSID를 독립된 공격 상태로 관리하기로 결정될 경우 상태 키를 다음과 같이 변경할 수 있다.

```text
source_id
→ (source_id, group_key)
```

## 6. 공격 확정 정책

`DetectionResult.state`가 `ATTACK`인 결과는 즉시 독립된 공격 사건이 아니라 공격 후보로 사용된다.

기본 설정은 다음과 같다.

| 설정 | 기본값 | 의미 |
|---|---:|---|
| `attack_count_threshold` | `1` | 공격 확정에 필요한 ATTACK 후보 수 |
| `candidate_interval` | `1.0`초 | 후보를 집계하는 최근 시간 범위 |
| `notification_interval` | `5.0`초 | 지속 공격 재알림 최소 간격 |

처리 방식은 다음과 같다.

1. 동일한 `source_id`에서 발생한 ATTACK 후보의 `window_end`를 저장한다.
2. 현재 후보 시각을 기준으로 1초보다 오래된 후보를 제거한다.
3. 남은 후보 수가 `attack_count_threshold` 이상이면 실제 공격으로 확정한다.
4. 최초 공격 확정 시 `AttackRecord`를 한 번 기록한다.
5. 최초 공격 확정 시 사용자 알림을 전송한다.
6. 공격 상태가 지속되면 마지막 알림 이후 5초 이상 지난 뒤 새로운 후보가 들어왔을 때 알림을 다시 전송한다.
7. 5초가 지났더라도 새로운 ATTACK 후보가 들어오지 않으면 별도 알림을 생성하지 않는다.
8. `NORMAL` 결과가 들어오면 해당 `source_id`의 공격 상태를 초기화한다.

## 7. 공격 기록

공격으로 최초 확정된 사건은 `AttackRecord`로 변환한다.

```python
AttackRecord(
    occurred_at="2026-10-01T12:30:00Z",
    source_id="capture-session-01",
    group_key="02:00:00:00:00:03",
)
```

공격 기록 위치:

```text
/var/lib/deauth-wips/records/attacks/
```

공격 기록 한 건마다 독립된 JSON 파일 하나를 생성한다.

예:

```text
/var/lib/deauth-wips/records/attacks/
├── 2026-10-01T12-30-00Z_a1b2c3.json
└── 2026-10-01T12-35-00Z_d4e5f6.json
```

공격 기록은 `contracts.encode_attack_record()`를 사용해 JSON으로 변환한다.

Desktop App은 완성된 공격 기록 파일을 읽어 공격 횟수와 최근 공격 정보를 표시한다.

## 8. 실패 기록

`ComponentFailure`는 다음 위치에 저장한다.

```text
/var/log/deauth-wips/failures/
```

실패 한 건마다 독립된 JSON 파일 하나를 생성한다.

실패 기록은 `contracts.encode_component_failure()`를 사용해 JSON으로 변환한다.

실패 기록의 `diagnostic_message`는 개발자 진단용 정보이므로 데스크톱 알림 본문에 직접 표시하지 않는다.

Desktop App의 읽기 권한은 공격 기록 디렉터리로 한정하며 실패 기록 디렉터리는 포함하지 않는다.

## 9. 원자적 파일 기록

Event Handler는 Desktop App이나 개발자가 작성 중인 JSON 파일을 읽지 않도록 다음 순서로 파일을 생성한다.

```text
기록 디렉터리 생성
→ 같은 디렉터리에 임시 파일 생성
→ JSON 내용 기록
→ flush
→ fsync
→ os.replace로 최종 파일명 게시
```

최종 파일은 생성 후 다시 수정하지 않는다.

파일명에는 다음 값을 사용한다.

```text
발생 시각 + UUID + .json
```

같은 시각에 여러 사건이 발생하더라도 UUID를 사용해 파일 이름 충돌을 방지한다.

테스트에서는 실제 `/var` 디렉터리를 사용하지 않고 `tmp_path`로 임시 디렉터리를 주입한다.

## 10. 사용자 알림

Event Handler가 생성하는 알림은 `contracts.NotificationEvent`를 사용한다.

허용된 필드는 다음 두 개뿐이다.

```text
title
body
```

공격 알림 예:

```json
{
  "title": "공격이 탐지되었습니다",
  "body": "Deauthentication 공격이 탐지되었습니다. 네트워크 연결 상태를 확인하세요."
}
```

감시 중단 알림 예:

```json
{
  "title": "네트워크 감시가 중단되었습니다",
  "body": "감시 기능에 문제가 발생했습니다. 프로그램 상태를 확인하세요."
}
```

다음 정보는 알림 객체에 임의로 추가하지 않는다.

- `source_id`
- `group_key`
- `score`
- `evidence`
- `diagnostic_message`

## 11. Notification Bridge 통신

Event Handler는 Linux 사용자 세션에서 실행되는 Notification Bridge에 Unix domain socket으로 알림을 전달한다.

소켓 경로는 직접 조립하지 않고 다음 공용 함수를 사용한다.

```python
notification_socket_path(user_id)
```

경로 형식:

```text
/run/user/{user_id}/deauth-wips/notification.sock
```

현재 구현의 전송 규격은 다음과 같다.

| 항목 | 값 |
|---|---|
| 소켓 종류 | Unix domain socket |
| 소켓 방식 | `SOCK_STREAM` |
| 문자 인코딩 | UTF-8 |
| 메시지 형식 | JSON |
| 메시지 구분 | JSON 뒤에 줄바꿈 추가 |
| 응답 | 기다리지 않음 |
| 기본 timeout | 1초 |
| 기본 최대 메시지 크기 | 64 KiB |

전송 예:

```text
{"title":"공격이 탐지되었습니다","body":"네트워크 연결 상태를 확인하세요."}\n
```

Notification Bridge 프로토콜이 변경되면 `notification_client.py`와 관련 테스트를 함께 수정해야 한다.

## 12. 알림 오류 처리

Notification Bridge가 실행되지 않거나 timeout이 발생해도 Event Handler 전체가 중단되면 안 된다.

알림 실패 처리 정책:

- 알림 전송 오류를 내부 로그에 기록한다.
- 공격 기록이 이미 생성됐다면 취소하거나 삭제하지 않는다.
- 다음 입력 이벤트 처리를 계속한다.
- `ComponentFailure` 알림이 실패해도 종료 요청은 실행한다.

## 13. 감시 종료

Event Handler는 `ComponentFailure`를 받았을 때 프로세스에서 직접 `sys.exit()`를 호출하지 않는다.

대신 공유된 `threading.Event`를 설정한다.

```python
shutdown_event.set()
```

Bootstrap은 종료 이벤트를 확인하고 다음 순서로 전체 프로세스를 정리한다.

```text
Packet Capture 중단
→ Detector 중단
→ Event Handler 종료
→ 남은 파일 버퍼 정리
→ 작업 스레드 join
→ wipsd 프로세스 종료
```

실패 기록이나 알림 전송 과정에서 예외가 발생하더라도 `shutdown_event`는 반드시 설정한다.

## 14. 디렉터리 구조

```text
src/
├── contracts/
└── event_handler/
    ├── __init__.py
    ├── handler.py
    ├── log_writer.py
    ├── notification.py
    ├── notification_client.py
    ├── state.py
    └── README.md

tests/
├── conftest.py
└── event_handler/
    ├── test_handler.py
    ├── test_log_writer.py
    ├── test_notification.py
    ├── test_notification_client.py
    └── test_state.py
```

## 15. 파일별 역할

| 파일 | 역할 |
|---|---|
| `handler.py` | 입력 분기, 기록·알림 호출, 큐 소비와 종료 제어 |
| `state.py` | 최근 1초 후보 집계, 최초 확정과 5초 재알림 판단 |
| `log_writer.py` | 공격·실패 레코드를 독립 JSON 파일로 원자적 기록 |
| `notification.py` | 공격·실패 `NotificationEvent` 생성 |
| `notification_client.py` | Unix domain socket을 통한 알림 전달 |
| `__init__.py` | Event Handler의 공개 인터페이스 |
| `README.md` | 역할, 입출력, 구현과 테스트 방법 문서화 |

## 16. 테스트

Event Handler 테스트만 실행:

```bash
python -m pytest tests/event_handler -v
```

전체 테스트 실행:

```bash
python -m pytest
```

문법 검사:

```bash
python -m compileall src
```

테스트에서 확인하는 내용은 다음과 같다.

- 공용 `NotificationEvent` 사용
- ATTACK 후보 집계
- 공격 최초 확정
- 5초 재알림 억제
- NORMAL 상태에서 공격 상태 초기화
- 공격·실패 독립 JSON 파일 생성
- 공용 JSON codec과의 호환성
- 임시 파일 제거
- Unix socket JSON 메시지 전송
- Notification Bridge 연결 실패 처리
- `ComponentFailure` 이후 종료 이벤트 설정

## 17. 실행 전 확인 사항

실제 구성요소와 통합하기 전에 다음 사항을 확인한다.

1. 공격 상태를 `source_id`만으로 구분할지 `(source_id, group_key)`로 구분할지
2. `NORMAL` 하나로 공격을 종료할지
3. `WARNING`에서 기존 공격 상태를 유지할지
4. Notification Bridge가 `SOCK_STREAM`을 사용하는지
5. JSON 메시지 끝을 줄바꿈으로 구분하는지
6. Bridge가 응답을 반환하는지
7. Bootstrap이 동일한 `shutdown_event`를 공유하는지
8. 실제 서비스 계정이 공격·실패 기록 디렉터리를 생성하고 쓸 권한이 있는지