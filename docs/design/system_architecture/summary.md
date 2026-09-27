# 시스템 아키텍처

세부 자료구조, 함수, 오류 처리, 성능 기준과 운영 정책은 이후 계층별 명세에서 다룬다.

## 1. 용어 정의

### 1.1 운영체제 관련 용어

| 용어 | 의미 |
|---|---|
| 백그라운드 프로세스 | 사용자의 지속적인 화면 조작 없이 운영체제에서 실행되는 프로그램이다. |
| 데몬(Daemon) | 시스템이 실행되는 동안 특정 기능을 지속적으로 제공하는 백그라운드 프로세스다. 이 시스템에서는 `wipsd(가명)`가 전체 감시 흐름을 실행하는 데몬을 가리킨다. |
| systemd | Linux에서 서비스의 시작, 종료, 재시작과 실행 상태를 관리하는 서비스 관리자다. |
| 프로세스(Process) | 운영체제로부터 독립된 메모리 공간과 실행 자원을 할당받은 프로그램 실행 단위다. |
| 스레드(Thread) | 하나의 프로세스 안에서 메모리를 공유하며 실행되는 작업 단위다. 패킷 수집처럼 지속적으로 대기하는 작업에 활용된다. |
| IPC | 서로 다른 프로세스가 데이터와 명령을 교환하는 방식의 총칭이다. |
| Unix domain socket | 한 Linux 시스템 안의 프로세스들이 파일 경로를 통해 통신하는 IPC 방식이다. 데몬과 Desktop Application 사이의 통신에 활용된다. |

### 1.2 시스템 아키텍처 관련 용어

| 용어 | 의미 |
|---|---|
| Packet Capture | 무선 인터페이스의 패킷 스트림을 읽고 탐지에 필요한 정보를 정규화하는 입력 계층이다. |
| NormalizedEvent | 수집한 패킷에서 공격 탐지에 필요한 정보만 추출해 Detector가 읽을 수 있도록 구성한 패킷 이벤트 한 건이다. |
| Detector | 정규화 이벤트를 Window 단위로 처리하고 규칙, 점수와 상태를 계산하는 탐지 계층이다. |
| DetectionResult | 특정 Window의 탐지 상태, 점수와 판단 근거를 표현하는 탐지 결과다. |
| Event Handler | Packet Capture와 Detector에서 발생한 탐지 결과와 `ComponentFailure`를 수집해 기록과 Linux 데스크톱 알림으로 변환하는 백그라운드 계층이다. |
| Desktop App | 사용자의 실행과 조작을 받아 감시 시작, 환경 설정과 결과 요약을 제공하는 그래픽 프로그램 계층이다. |
| NotificationEvent | 공격 탐지 또는 감시 중단처럼 사용자의 인지가 필요한 상황을 데스크톱 알림 정보로 표현한 이벤트다. |
| [Notification Bridge](https://specifications.freedesktop.org/notification/latest-single/) | 시스템 데몬에서 생성된 NotificationEvent를 로그인한 사용자의 세션 알림 서비스로 전달하는 백그라운드 연결 요소다. |
| Unix domain socket API | Event Handler와 Desktop App이 Unix domain socket을 통해 이벤트와 사용자 요청을 교환하는 로컬 상호작용 방식이다. |

### 1.3 핵심 데이터 예시

다음 예시는 계층 사이에서 전달되는 데이터의 의미를 보여준다. 전체 필드와 형식은 각 상호작용 스키마에서 다룬다.

#### NormalizedEvent

Packet Capture가 관찰한 패킷 한 건에서 시각, 주소, 프레임 종류, 사유 코드와 신호 세기처럼 공격 탐지에 사용하는 정보만 추출한 값이다. Detector는 원본 패킷 전체를 직접 해석하지 않고 이 이벤트를 입력으로 사용한다.

```json
{
  "schema_version": "1.0",
  "source_id": "capture-session-01",
  "source_record_id": "packet-0042",
  "event_time": 1790542800.125,
  "frame_type": 0,
  "frame_subtype": 12,
  "sa": "02:00:00:00:00:01",
  "da": "02:00:00:00:00:02",
  "bssid": "02:00:00:00:00:03",
  "reason_code": 7,
  "signal_dbm": -48,
  "channel": 6
}
```

#### DetectionResult

Detector가 여러 `NormalizedEvent`를 하나의 시간 Window로 묶어 판정한 결과다. 패킷 한 건에 대한 판단이 아니라, 같은 탐지 그룹에서 일정 시간 동안 관찰된 패턴의 상태와 근거를 나타낸다.

```json
{
  "source_id": "capture-session-01",
  "window_start": 1790542800.0,
  "window_end": 1790542801.0,
  "group_key": "source-and-bssid-group-01",
  "state": "ATTACK",
  "normalized_score": 0.92,
  "activated_rule_ids": ["deauth.burst_count"],
  "evidence": {
    "deauth.burst_count": {
      "observed_count": 24
    }
  }
}
```

#### ComponentFailure

Packet Capture 또는 Detector가 감시를 계속할 수 없는 상황을 Event Handler에 알리는 값이다. 공격 판정과는 별개이며, 실패가 발생한 구성 요소와 시각, 운영체제나 라이브러리가 제공한 진단 메시지를 담는다.

```json
{
  "source": "packet_capture",
  "occurred_at": "2026-09-28T04:15:00Z",
  "diagnostic_message": "Network interface is no longer available"
}
```

## 2. 구조

시스템은 Linux의 `systemd`가 실행하는 `wipsd` 데몬과 사용자가 실행하는 Desktop App으로 구성된다. `wipsd` 내부의 실시간 처리 흐름은 Packet Capture, Detector, Event Handler의 순서로 이어진다.

```text
Linux systemd ──────── wipsd daemon
                         │
                         ├─ Packet Capture
                         │          │
                         │          ▼ NormalizedEvent
                         ├─ Detector
                         │          │
                         │          ▼ DetectionResult
                         └─ Event Handler
                                    │
                     ┌──────────────┴──────────────┐
             Notification Bridge        Unix domain socket API
                     │                             │
                     ▼                             ▼
          Linux 데스크톱 알림 서비스          Desktop App
                                                   │
                                      ┌────────────┴────────────┐
                                      ▼                         ▼
                                   감시 시작                 사용자 설정
```

Packet Capture, Detector와 Event Handler는 하나의 데몬 프로세스 안에서 동작한다. Desktop App은 데몬과 별도의 프로세스로 존재하며 사용자가 실행하거나 데스크톱 로그인 과정에서 자동으로 실행된다.

데몬은 Desktop App의 화면 표시 여부와 독립된 백그라운드 감시 서비스로 표현된다. 공격 탐지와 감시 중단은 Event Handler에서 생성되어 사용자 세션의 Linux 데스크톱 알림 서비스로 전달된다.

### 2.1 계층별 역할

#### 2.1.1 Packet Capture

Packet Capture는 실시간 패킷 스트림과 탐지기 사이의 입력 경계를 표현한다.

- Linux 무선 인터페이스에서 패킷을 읽는 기능
- Deauthentication 탐지와 관련된 패킷을 필터링하는 기능
- 원시 패킷 필드를 공통 이벤트 형태로 변환하는 기능
- 캡처 세션과 이벤트 순서를 표현하는 기능
- 패킷 수집과 정규화를 지속할 수 없을 때 `ComponentFailure`를 제공하는 기능

이 계층의 출력은 `NormalizedEvent`와 `ComponentFailure`이며, 패킷 캡처 환경과 후속 계층을 연결한다.

#### 2.1.2 Detector

Detector는 코드에 포함된 탐지 파라미터에 따라 실시간 이벤트를 판정하는 핵심 계층이다.

- `NormalizedEvent`를 시간 순서에 따라 처리하는 기능
- 이벤트를 Window 단위로 구성하는 기능
- 탐지 규칙과 점수를 계산하는 기능
- 그룹별 지속성과 탐지 상태를 관리하는 기능
- 판단 상태와 근거를 `DetectionResult`로 생성하는 기능
- 탐지 처리를 지속할 수 없을 때 `ComponentFailure`를 제공하는 기능

Detector는 하나의 Detector Worker가 상태를 소유하는 형태로 표현된다. 이 형태는 Window 상태와 이벤트 순서를 하나의 실행 흐름에서 연결한다.

#### 2.1.3 Event Handler

Event Handler는 백그라운드 감시 과정에서 발생한 정보를 제품 수준의 사건으로 정리한다.

- 로그를 기록하는 기능
  - 공격으로 확정된 사건을 공격 로그로 기록하는 기능
  - `ComponentFailure`와 진단 메시지를 디버깅용 감시 실패 로그로 기록하는 기능
- 사용자에게 전달할 사건을 `NotificationEvent`로 변환하고 Notification Bridge로 전송하는 기능
- 감시 기능이 중단된 경우 `wipsd` 데몬의 실행을 종료하는 기능

로그는 Desktop App이 읽을 수 있는 앱 데이터 디렉터리의 로그 영역에 저장된다. 공격 로그와 감시 실패 로그는 목적에 따라 구분된 구조를 가지며, Desktop App은 이 가운데 사용자에게 제공할 공격 기록을 읽어 결과 통계와 최근 공격 정보를 구성한다. 감시 실패 로그는 개발 과정의 원인 확인을 위한 진단 기록으로 활용된다.

이 계층은 패킷과 탐지 상태를 데몬 내부의 기록과 사용자 알림에 적합한 정보로 정리하고, 감시 흐름의 종료를 처리하는 영역이다.

#### 2.1.4 Desktop App

Desktop App은 사용자가 직접 실행하고 조작하는 제품의 그래픽 인터페이스다. 시스템 실행, 사용자 환경 설정, 탐지 통계 기능을 하나의 화면 접점으로 제공한다.

- 사용자의 조작으로 WIPS 감시 시작을 요청하는 기능 (시스템 실행)
- 컴퓨터 또는 데스크톱 로그인 시 자동 실행 여부를 설정하는 기능 (환경 설정)
- 앱 표시 언어를 설정하는 기능 (환경 설정)
- 제품 및 라이선스 정보를 표시하는 기능 (그냥 넣으면 멋있으니까)
- 앱 데이터 디렉터리의 공격 로그를 읽어 공격 횟수와 최근 공격 기록을 표시하는 기능 (통계)
사용자 환경 설정은 Desktop App 내부에서 관리된다. 공격 로그는 Event Handler가 기록하고 Desktop App이 읽는 공유 기록 영역이며, 감시 실패 로그는 개발자 진단을 위한 기록 영역이다. 공격 탐지와 감시 중단 팝업은 Event Handler의 알림 흐름에 속한다.

## 3. 계층 간 상호작용

### 3.1 실시간 데이터 상호작용

| 생산 계층 | 소비 계층 | 전달 대상 | 상호작용 역할 |
|---|---|---|---|
| 무선 인터페이스 | Packet Capture | 원시 패킷 스트림 | 실제 네트워크에서 관찰된 프레임을 수집 계층에 제공한다. |
| Packet Capture | Detector | `NormalizedEvent` | 캡처 환경의 패킷을 탐지기가 읽을 수 있는 공통 이벤트로 전달한다. |
| Detector | Event Handler | `DetectionResult` | Window별 상태, 점수와 판단 근거를 사건 처리 계층에 전달한다. |
| Packet Capture와 Detector | Event Handler | `ComponentFailure` | 구성 요소가 감시 기능을 지속할 수 없다는 사실을 전달한다. |
| Event Handler | Notification Bridge | `NotificationEvent` | 공격 탐지와 감시 중단을 사용자 세션에 전달할 알림 정보로 구성한다. |
| Notification Bridge | Linux 데스크톱 알림 서비스 | 데스크톱 알림 요청 | 사용자 세션의 상태 영역에 팝업 알림을 표시한다. |

Packet Capture와 Detector 사이의 상호작용은 데몬 내부의 이벤트 전달 흐름으로 표현된다. Detector와 Event Handler 사이의 상호작용은 탐지 결과 전달로, 각 처리 계층과 Event Handler 사이의 상호작용은 `ComponentFailure` 전달로 표현된다.

### 3.2 실행 및 상태 상호작용

| 생산 계층 | 소비 계층 | 전달 대상 | 상호작용 역할 |
|---|---|---|---|
| Desktop App | systemd | 서비스 등록·활성화·실행 요청 | 운영체제에 `wipsd`의 백그라운드 실행을 요청하는 외부 시작점을 표현한다. |
| Packet Capture | Event Handler | `ComponentFailure` | 패킷 수집 또는 정규화 기능을 지속할 수 없다는 사실을 전달한다. |
| Detector | Event Handler | `ComponentFailure` | 이벤트 처리 또는 탐지 판정 기능을 지속할 수 없다는 사실을 전달한다. |
| Event Handler | `wipsd` 프로세스 | 프로세스 종료 | `ComponentFailure` 수용 이후 감시 실패 기록과 알림 전송을 마치고 데몬 스스로 실행을 종료하는 흐름을 표현한다. |
