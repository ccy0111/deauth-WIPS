# 시스템 아키텍처

## 1. 용어 정의

### 1.1 운영체제 관련 용어

| 용어 | 의미 |
|---|---|
| 프로세스(Process) | 운영체제로부터 독립된 메모리 공간과 실행 자원을 할당받은 프로그램 실행 단위 |
| 스레드(Thread) | 하나의 프로세스 안에서 메모리를 공유하며 실행되는 작업 단위. 패킷 수집처럼 지속적으로 대기하는 작업에 활용됨 |
| 데몬(Daemon) | 운영체제가 실행하는 백그라운드 프로세스 |
| systemd | Linux에서 서비스의 시작, 종료, 재시작과 실행 상태를 관리하는 서비스 관리자 |
| IPC | 서로 다른 프로세스가 데이터와 명령을 교환하는 방식의 총칭 |

### 1.2 시스템 아키텍처 관련 용어

| 용어 | 의미 |
|---|---|
| Packet Capture | 무선 인터페이스의 패킷 스트림을 읽고 탐지에 필요한 정보를 정규화하는 입력 계층 |
| Detector | 정규화 이벤트를 Window 단위로 처리하고 규칙, 점수와 상태를 계산하는 탐지 계층 |
| Event Handler | Packet Capture와 Detector에서 발생한 탐지 결과 및 에러를 수집해 기록과 Linux 데스크톱 알림으로 변환하는 백그라운드 계층 |
| NormalizedEvent | 수집한 패킷에서 공격 탐지에 필요한 정보만 추출해 Detector가 읽을 수 있도록 구성한 패킷 이벤트 |
| DetectionResult | 특정 Window의 탐지 상태, 점수와 판단 근거를 표현하는 런타임 탐지 결과 |
| AttackRecord | Event Handler가 실제 공격으로 확정해 파일로 보존하고 Desktop App이 읽는 공격 기록 |
| Desktop App | 사용자의 실행과 조작을 받아 감시 시작, 환경 설정과 결과 요약을 제공하는 그래픽 프로그램 계층 |
| NotificationEvent | 공격 탐지 또는 감시 중단처럼 사용자의 인지가 필요한 상황을 데스크톱 알림 정보로 표현한 이벤트 |
| [Notification Bridge](https://specifications.freedesktop.org/notification/latest-single/) | NotificationEvent를 세션 알림 서비스로 전달하는 백그라운드 연결 요소 (링크 참조) |

### 1.3 핵심 데이터 예시

#### NormalizedEvent

Packet Capture가 관찰한 패킷 한 건에서 시각, 프레임 종류, 주소, sequence number와 retry 여부처럼 공격 탐지에 사용하는 정보만 추출한 값.

```json
{
  "source_id": "capture-session-01",
  "source_record_id": "packet-0042",
  "event_time": 12.125,
  "frame_type": 0,
  "frame_subtype": 12,
  "sa": "02:00:00:00:00:01",
  "da": "02:00:00:00:00:02",
  "bssid": "02:00:00:00:00:03",
  "sequence_number": 42,
  "retry": false
}
```

#### DetectionResult

Detector가 여러 `NormalizedEvent`를 하나의 시간 Window로 묶어 판정한 결과

```json
{
  "source_id": "capture-session-01",
  "window_start": 12.0,
  "window_end": 12.5,
  "group_key": "02:00:00:00:00:03",
  "state": "ATTACK",
  "score": 1.0,
  "evidence": {
    "raw_deauth_count": 24,
    "deduplicated_deauth_count": 20,
    "duplicate_retry_count": 4,
    "maximum_burst_count": 20
  }
}
```

#### ComponentFailure

Packet Capture 또는 Detector가 작업을 계속할 수 없는 상황을 Event Handler에 알리는 값.
실패가 발생한 구성 요소와 시각, 운영체제나 라이브러리가 제공한 진단 메시지를 포함함

```json
{
  "source": "packet_capture",
  "occurred_at": "2026-09-28T04:15:00Z",
  "diagnostic_message": "Network interface is no longer available"
}
```

#### AttackRecord

Event Handler가 실제 공격으로 확정한 시각과 대상을 Desktop App의 통계 및 최근 공격 조회에 필요한 최소 정보로 기록한 값.

```json
{
  "occurred_at": "2026-09-30T04:15:00Z",
  "source_id": "capture-session-01",
  "group_key": "02:00:00:00:00:03"
}
```

## 2. 구조

```text
Desktop App
     │ 감시 시작
     ▼
Linux systemd
     │ wipsd 서비스 실행
     ▼
wipsd
     │
     ├─ Packet Capture
     │        │
     │        ▼ NormalizedEvent
     ├─ Detector
     │        │
     │        ▼ DetectionResult
     └─ Event Handler
              │ NotificationEvent
              │ Unix domain socket API
              ▼
       Notification Bridge
              │
              ▼
Linux 데스크톱 알림 서비스
```

Packet Capture, Detector와 Event Handler는 하나의 데몬 프로세스(wips) 안에서 동작함
Desktop App은 데몬과 별도의 프로세스로 존재하며 사용자가 아이콘을 클릭해 실행하는 리눅스 프로그램임

### 2.1 계층별 역할

#### 2.1.1 Packet Capture

Packet Capture는 실시간 패킷 스트림과 탐지기 사이의 입력 경계를 표현

- Linux 무선 인터페이스에서 패킷을 읽는 기능
- Deauthentication 탐지와 관련된 패킷을 필터링하는 기능
- 원시 패킷 필드를 'NormalizedEvent' 변환하는 기능
- 캡처 세션과 이벤트 순서를 표현하는 기능
- 패킷 수집과 정규화를 지속할 수 없을 때 `ComponentFailure`를 제공하는 기능

#### 2.1.2 Detector

Detector는 탐지 규칙에 따라 실시간 이벤트를 판정함

- `NormalizedEvent`를 시간 순서에 따라 처리하는 기능
- 이벤트를 Window 단위로 구성하는 기능
- 탐지 규칙과 점수를 계산하는 기능
- 그룹별 지속성과 탐지 상태를 관리하는 기능
- 판단 상태와 근거를 `DetectionResult`로 생성하는 기능
- 탐지 처리를 지속할 수 없을 때 `ComponentFailure`를 제공하는 기능

#### 2.1.3 Event Handler

Event Handler는 백그라운드 감시 과정에서 발생한 정보를 로그로 기록하고, 사용자에게 알림을 전송함

- 로그를 기록하는 기능
  - 공격으로 확정된 사건을 `/var/lib/deauth-wips/records/attacks/`에 독립된 `AttackRecord` JSON 파일로 기록하는 기능
  - `ComponentFailure`와 진단 메시지를 `/var/log/deauth-wips/failures/`에 독립된 JSON 파일로 기록하는 기능
- 같은 `source_id`의 최근 1초 `ATTACK` 후보 수가 `attack_count_threshold` 이상일 때 실제 공격으로 확정하는 기능
- 같은 공격 상태가 이어질 때 마지막 공격 알림으로부터 5초가 지난 뒤 들어온 공격 후보에서 알림을 다시 전송하는 기능
- 사용자에게 전달할 사건을 `NotificationEvent`로 변환하고 Notification Bridge로 전송하는 기능
- 감시 기능이 중단된 경우 `wipsd` 데몬의 실행을 종료하는 기능

공격 기록은 생성 후 다시 쓰지 않으며 Desktop App이 읽을 수 있는 영역이다. 감시 실패 기록도 생성 후 다시 쓰지 않는 개발자 진단 영역이며 Desktop App의 읽기 범위에는 포함되지 않는다.

##### 시스템 상태 정의

Event Handler는 각 `source_id`에 대해 `NORMAL`과 `ATTACK` 두 상태를 관리한다. BSSID 유무나 개별 BSSID 그룹의 상태는 시스템 상태를 분리하는 기준이 아니다.

- 초기 상태는 `NORMAL`이다.
- 같은 `source_id`의 최근 `1.0`초 `ATTACK` 후보 수가 `attack_count_threshold` 이상이면 `NORMAL`에서 `ATTACK`으로 전이한다.
- 공격 확정 조건이 마지막으로 성립한 뒤 `5.0`초 동안 다시 성립하지 않으면 `ATTACK`에서 `NORMAL`로 전이한다.
- 개별 BSSID 그룹의 `NORMAL` 또는 `WARNING` 결과만으로 전체 공격 상태를 즉시 해제하지 않는다.
- 입력이 없던 시간의 전이는 다음 `DetectionResult`를 수신할 때 경과 시간을 기준으로 적용한다.
- 공격 기록과 최초 알림은 `NORMAL`에서 `ATTACK`으로 전이할 때 생성한다. 공격 중 반복 알림은 마지막 알림 이후 `5.0`초가 지난 `ATTACK` 후보에서 생성한다.

#### 2.1.4 Desktop App

Desktop App은 사용자가 직접 실행하고 조작하는 제품의 그래픽 인터페이스.
시스템 실행, 사용자 환경 설정, 탐지 통계 기능을 하나의 화면 접점으로 제공함

- 사용자의 조작으로 공격 탐지를 요청하는 기능 (시스템 실행)
- 컴퓨터 또는 데스크톱 로그인 시 자동 실행 여부를 설정하는 기능 (환경 설정)
- 앱 표시 언어를 설정하는 기능 (환경 설정)
- 앱 데이터 디렉터리의 공격 로그를 읽어 공격 횟수와 최근 공격 기록을 표시하는 기능 (통계)
- 제품 및 라이선스 정보를 표시하는 기능 (그냥 넣으면 멋있으니까)

사용자 환경 설정은 Desktop App 내부에서 관리됨

## 3. 계층 간 상호작용

### 3.1 실시간 데이터 상호작용

| 생산 계층 | 소비 계층 | 전달 대상 | 상호작용 역할 |
|---|---|---|---|
| 무선 인터페이스 | Packet Capture | 원시 패킷 스트림 | 실제 네트워크에서 관찰된 프레임을 수집 계층에 제공 |
| Packet Capture | Detector | `NormalizedEvent` | 캡처 환경의 패킷을 탐지기가 읽을 수 있는 공통 이벤트로 전달 |
| Detector | Event Handler | `DetectionResult` | Window별 상태, 점수와 판단 근거를 사건 처리 계층에 전달 |
| Event Handler | Desktop App | `AttackRecord` JSON 파일 | 확정된 공격을 파일로 기록하고 통계와 최근 공격 조회에 제공 |
| Event Handler | Notification Bridge | `NotificationEvent` | 공격 탐지와 감시 중단을 알림 정보로 구성 |
| Notification Bridge | Linux 데스크톱 알림 서비스 | 데스크톱 알림 요청 | 사용자 세션의 상태 영역에 팝업 알림을 표시 |


### 3.2 실행 및 상태 상호작용

| 생산 계층 | 소비 계층 | 전달 대상 | 상호작용 역할 |
|---|---|---|---|
| Desktop App | systemd | 서비스 등록·활성화·실행 요청 | 운영체제에 `wipsd`의 백그라운드 실행을 요청 |
| Packet Capture | Event Handler | `ComponentFailure` | 패킷 수집 또는 정규화 기능을 지속할 수 없음을 전달 |
| Detector | Event Handler | `ComponentFailure` | 이벤트 처리 또는 탐지 판정 기능을 지속할 수 없다는 사실 전달 |
| Event Handler | `wipsd` 프로세스 | 프로세스 종료 | `ComponentFailure` 수용 이후 감시 실패 기록과 알림 전송을 마치고 스스로 실행을 종료  |

## 4. Bootstrap

### 4.1 Bootstrap의 존재 이유

Packet Capture, Detector와 Event Handler는 각자의 공개 입·출력에 의존하는 독립 구성 요소다. 이 구성 요소들이 하나의 `wipsd` 데몬으로 실행되려면 인스턴스와 큐를 생성하고, 생산자의 출력을 소비자의 입력에 연결하며, 실행 시작과 종료 순서를 관리하는 조립 영역이 필요하다. Bootstrap은 `systemd`가 실행하는 진입점에서 이 조립을 담당한다.

Bootstrap은 계층 구현과 공용 인터페이스를 결합해 하나의 실행 가능한 감시 파이프라인을 구성하는 역할을 한다.

### 4.2 캡처 시작 시점과 단조 시계

실시간 탐지의 시간축은 시스템의 날짜·시각이나 패킷에 기록된 시각과 분리된다. Bootstrap은 Packet Capture가 시작되는 순간의 단조 시계 값을 캡처 시작 기준점으로 보존하고, 그 기준점부터 흐른 시간을 초 단위로 반환하는 하나의 공용 단조 시계 함수를 반드시 구성한다.

Packet Capture는 이 함수가 반환한 값을 `NormalizedEvent.event_time`으로 사용한다. Detector도 같은 함수를 현재 시각으로 사용해 Window 종료 여부를 판단한다. 두 계층이 같은 기준점과 같은 단조 시계 함수를 공유하므로 이벤트 시각과 Window 진행 시각이 하나의 시간축에서 비교된다.

단조 시계 값은 실행 중 뒤로 이동하지 않는다. 운영체제의 실제 날짜·시각 변경과 패킷 내부 timestamp의 차이는 탐지 Window 진행에 영향을 주지 않는다. 실제 발생 날짜·시각이 필요한 공격 기록과 실패 기록에는 이 시간축과 별도로 UTC 시각을 사용한다.
