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
| [Notification Bridge](notification_bridge/notification_bridge.md) | NotificationEvent를 사용자 session bus의 Freedesktop 알림 서비스로 전달하는 별도 백그라운드 프로세스 |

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

Packet Capture, Detector와 Event Handler는 하나의 `wipsd` 데몬 프로세스 안에서 동작한다.
Desktop App과 Notification Bridge는 데몬과 분리된 사용자 세션 프로세스다. Desktop App은 사용자가 직접 실행하는 그래픽 프로그램이고, Notification Bridge는 사용자 로그인 세션 동안 백그라운드에서 동작한다.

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

#### 2.1.5 Notification Bridge

Notification Bridge는 Event Handler의 `NotificationEvent`를 사용자 세션의 Freedesktop 알림 호출로 변환하는 인프라 어댑터

- 실행 사용자의 `/run/user/{uid}/deauth-wips/notification.sock`에서 `JSON + LF + EOF` 알림 이벤트를 순서대로 수신하는 기능
- 입력을 `NotificationEvent` 계약에 따라 검증하는 기능
- 사용자 D-Bus session bus의 `org.freedesktop.Notifications.Notify`를 호출하는 기능
- 잘못된 입력이나 일시적인 알림 서비스 실패를 격리하고 다음 이벤트를 계속 처리하는 기능
- systemd user service로 로그인 세션과 함께 시작·종료하고 자신이 생성한 socket을 정리하는 기능
- `wipsd`와 독립적으로 실행하며 전달 실패 이벤트를 저장하거나 재생하지 않는 기능

구체적인 프로토콜과 오류 처리는 [Notification Bridge 기능 명세](notification_bridge/notification_bridge.md)에서 정의한다.

## 3. 계층 간 상호작용

### 3.1 실시간 데이터 상호작용

| 생산 계층 | 소비 계층 | 전달 대상 | 상호작용 역할 |
|---|---|---|---|
| 무선 인터페이스 | Packet Capture | 원시 패킷 스트림 | 실제 네트워크에서 관찰된 프레임을 수집 계층에 제공 |
| Packet Capture | Detector | `NormalizedEvent` | 캡처 환경의 패킷을 탐지기가 읽을 수 있는 공통 이벤트로 전달 |
| Detector | Event Handler | `DetectionResult` | Window별 상태, 점수와 판단 근거를 사건 처리 계층에 전달 |
| Event Handler | Desktop App | `AttackRecord` JSON 파일 | 확정된 공격을 파일로 기록하고 통계와 최근 공격 조회에 제공 |
| Event Handler | Notification Bridge | `NotificationEvent` JSON + LF + EOF | 공격 탐지와 감시 중단 알림을 대상 사용자 UID의 Unix socket으로 최선 노력 전송 |
| Notification Bridge | Linux 데스크톱 알림 서비스 | D-Bus `Notify` 호출 | 사용자 session bus를 통해 팝업 표시를 요청 |


### 3.2 실행 및 상태 상호작용

| 생산 계층 | 소비 계층 | 전달 대상 | 상호작용 역할 |
|---|---|---|---|
| Desktop App | systemd | 서비스 등록·활성화·실행 요청 | 운영체제에 `wipsd`의 백그라운드 실행을 요청 |
| systemd user manager | Notification Bridge | 사용자 프로세스 시작·종료 | 로그인 세션에서 Bridge를 시작하고 로그아웃 또는 service stop에서 정리 |
| Packet Capture | Event Handler | `ComponentFailure` | 패킷 수집 또는 정규화 기능을 지속할 수 없음을 전달 |
| Detector | Event Handler | `ComponentFailure` | 이벤트 처리 또는 탐지 판정 기능을 지속할 수 없다는 사실 전달 |
| Event Handler | `wipsd` 프로세스 | 프로세스 종료 | `ComponentFailure` 수용 이후 감시 실패 기록과 알림 전송을 마치고 스스로 실행을 종료  |

## 4. 실행 프로그램 구성

실행 프로그램 구성(Application Assembly)은 독립적으로 구현된 계층을 사용자가 실행할 수 있는 프로그램 단위로 조립하고, 각 프로그램의 진입점과 실행 경계를 정의하는 영역이다. 제품의 구성 요소와 운영체제 자원을 연결하는 구성 영역이다.

WIPS는 시스템 서비스인 `wipsd`, 사용자 세션 백그라운드 프로그램인 Notification Bridge와 사용자가 직접 실행하는 Desktop App을 서로 독립된 실행 프로그램으로 구성한다. 세 프로그램은 실행 주체와 생명주기가 다르므로 각각의 구성 방식을 가진다.

### 4.1 `wipsd` Bootstrap

Bootstrap은 `wipsd`의 구성 루트(Composition Root)다. Packet Capture, Detector와 Event Handler의 인스턴스 및 계층 사이의 큐를 생성하고 공개 인터페이스를 연결해 하나의 데몬 프로세스를 조립 후 실행한다. systemd가 `wipsd` 진입점을 호출하면 Bootstrap이 감시 파이프라인의 시작, 종료와 자원 정리를 조율한다.

Bootstrap은 실행 환경을 확인하고 조립에 필요한 값과 객체를 각 구성 요소에 주입하며, 운영체제 종료 신호나 구성 요소 실패를 데몬 전체의 종료 절차로 연결한다. Desktop App과 Notification Bridge는 `wipsd` 프로세스에 포함하지 않는다.

실행환경, 공용 시계, 큐, 스레드와 종료 동작의 상세 요구사항은 [Bootstrap 기능 명세](bootstrap/bootstrap.md)에서 정의한다. 탐지 규칙과 상태 전이 파라미터는 런타임 환경값이 아니며 새 튜닝 결과는 제품 버전 업데이트로 배포한다.

#### 테스트 및 디버깅

각 계층의 기능 요구사항은 독립적으로 검증하므로 Bootstrap 검증은 계층 내부 구현보다 완성된 `wipsd`의 동작에 초점을 둔다. 주요 유스케이스에 따라 실행 프로그램에 입력을 제공하고 기록, 알림, 프로세스 상태와 종료 결과처럼 외부에서 관찰할 수 있는 결과를 확인하는 블랙박스 테스트가 필요하다. 개발 환경의 디버깅과 제품 환경의 systemd 실행은 가능한 한 같은 진입점과 조립 경로를 사용한다.

### 4.2 Desktop App 빌드와 번들

Desktop App은 `wipsd` Bootstrap과 별개의 진입점에서 실행된다. 향후 실행 파일이나 설치 가능한 번들을 구성할 때에는 Desktop App 코드, 사용자 인터페이스 자원과 런타임 의존성을 하나의 배포 단위로 묶는다. 이 과정은 Desktop App을 사용자 세션에서 실행 가능한 프로그램으로 만드는 책임을 가지며, 데몬 내부 계층을 조립하거나 함께 실행하지 않는다.

### 4.3 Notification Bridge 구성

Notification Bridge는 `wipsd` 및 Desktop App과 별개의 `cmd/notification-bridge` 진입점을 가지며 `deauth-wips-notification-bridge.service` systemd user service가 사용자 로그인 세션 동안 관리한다. Bridge는 실행 사용자의 UID와 상속받은 D-Bus session bus만 사용하고 다른 사용자 UID를 실행 인자로 받지 않는다. 제품 설치 시 `wipsd` 설정의 `notification_user_id`가 Bridge를 실행할 사용자 UID와 일치하도록 구성한다.

Bridge는 Desktop App과 `wipsd`의 실행 여부와 무관하게 사용자 로그인 세션 동안 동작한다. `wipsd`가 종료되면 별도의 상태 동기화나 종료 요청 없이 다음 연결을 기다린다. 로그인 전, Bridge 정지 또는 D-Bus 실패 중에도 `wipsd`의 공격·실패 기록은 계속 생성되며 전달하지 못한 데스크톱 알림은 저장하거나 재생하지 않는다. 세부 실행, 보안, timeout과 진단 계약은 [Notification Bridge 기능 명세](notification_bridge/notification_bridge.md)를 단일 원본으로 사용한다.
