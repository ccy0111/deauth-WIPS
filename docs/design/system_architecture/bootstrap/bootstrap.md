# Bootstrap 기능 명세

## 역할

Bootstrap은 `wipsd` 데몬 프로세스의 구성 루트(Composition Root)다. Packet Capture, Detector와 Event Handler를 생성하고 각 계층의 공개 인터페이스를 프로세스 내부 큐로 연결한다. systemd가 실행한 하나의 `wipsd` 프로세스 안에서 감시 파이프라인의 시작, 정상 종료, 실패 종료와 자원 정리를 조율한다.

Bootstrap은 별도의 도메인 계층이 아니다. 패킷 정규화, 탐지 판정, 공격 상태 관리, 기록과 알림 내용을 직접 구현하지 않는다. Desktop App과 Notification Bridge도 `wipsd` 프로세스에 포함하지 않는다.

## 입력

- monitor mode로 준비된 Linux 무선 인터페이스 이름
- 인터페이스에 설정된 Wi-Fi 채널
- Notification Bridge를 실행하는 단일 사용자 세션의 `notification_user_id`
- 운영체제가 전달하는 `SIGINT`, `SIGTERM` 종료 신호
- Packet Capture와 Detector가 생성하는 `ComponentFailure`

탐지 규칙과 상태 전이 파라미터는 실행 시 선택하는 입력이 아니다. `contracts/params.py`의 버전 고정값을 사용하며, 튜닝 결과가 변경되면 새 제품 버전으로 배포한다.

Packet Capture의 프레임 및 BSSID 필터와 원본 PCAP 저장 여부도 실행 입력으로 받지 않는다. `bootstrap/config.py`의 버전 고정값에 따라 Deauthentication 프레임만 Detector에 전달하고, 특정 BSSID로 제한하지 않으며 원본 PCAP을 저장하지 않는다.

## 공개 인터페이스

`src/bootstrap`은 다음 공개 실행 함수를 제공한다.

```python
def run(
    *,
    interface: str,
    channel: int,
    notification_user_id: int,
) -> int:
    ...
```

- `interface`는 monitor mode로 준비된 Linux 무선 인터페이스 이름이다.
- `channel`은 해당 인터페이스에 설정된 Wi-Fi 채널이다.
- `notification_user_id`는 Notification Bridge를 systemd user service로 실행하는 단일 데스크톱 사용자 UID다. Bootstrap이 Bridge를 시작하거나 Bridge에 UID를 실행 인자로 전달하는 값은 아니다.

Bootstrap은 `notification_user_id`로 대상 경로 `/run/user/{uid}/deauth-wips/notification.sock`을 사용하는 `NotificationClient`를 생성하고 완성된 클라이언트를 Event Handler에 주입한다. Event Handler는 사용자 ID나 Unix socket 경로를 직접 알지 않는다. 설치 과정은 이 값이 Bridge 실행 사용자의 실제 UID와 일치하도록 구성한다. 현재 제품은 한 컴퓨터에서 한 명의 데스크톱 사용자가 사용하는 환경을 전제로 하며, 활성 사용자 자동 탐색과 다중 사용자 알림은 후속 리팩터링 범위로 둔다.

Bridge는 `wipsd` 프로세스와 별개의 user service다. Bootstrap은 Bridge를 시작·종료·감시하지 않으며 Bridge 부재나 알림 전송 실패를 데몬 종료 사유로 바꾸지 않는다.

`cmd/wipsd`는 `run_configured()`에 검증된 실행환경 설정을 전달한다. 기본 `monitor` 소스는 `run()`을 호출하고, `local` 소스는 같은 파이프라인에 로컬 입력을 연결한다. 반환된 exit code는 운영체제에 전달한다.

## 실행환경 설정

제품 설치 환경에 따라 달라지는 값은 `/etc/deauth-wips/wipsd.toml`에 저장한다. 저장소의 [`config/wipsd.example.toml`](../../../../config/wipsd.example.toml)은 배포용 예시이며 실제 장치와 사용자에 맞는 값은 설치 과정에서 별도 파일로 작성한다.

```toml
[packet_capture]
source = "monitor"
interface = "mon0"
channel = 1

[notification]
user_id = 1000
```

- `source`는 `monitor` 또는 `local`이며 생략 시 `monitor`다. `monitor`는 비어 있지 않은 `interface`와 boolean이 아닌 양의 정수 `channel`을 요구한다.
- `local`은 `/run/deauth-wips/input.sock`을 읽는다. 무선 인터페이스와 채널은 생략할 수 있으며, 함께 남겨두면 `monitor` 설정으로 복귀할 때 사용할 수 있다.
- `user_id`는 boolean이 아닌 0 이상의 정수여야 한다.
- 필수 항목 누락, 알 수 없는 항목, 잘못된 자료형이나 범위는 시작 실패로 처리한다.
- 설정을 읽거나 검증하는 동안에는 워커 스레드와 캡처 소켓을 생성하지 않는다.

큐 크기와 대기 시간은 `bootstrap/config.py`, 탐지 및 상태 파라미터는 `contracts/params.py`의 버전 고정값을 사용한다. Packet Capture는 같은 모듈의 `deauth`, BSSID 제한 없음, PCAP 저장 안 함 값을 사용하며 실행환경 설정으로 덮어쓸 수 없다.

`src/bootstrap/settings.py`는 TOML 파일을 읽고 검증된 불변 설정 객체를 반환한다. Python 3.11 이상에서는 표준 `tomllib`, Python 3.10에서는 호환 패키지 `tomli`를 사용한다. `cmd/wipsd`는 `--config`로 설정 경로를 받아 이 로더를 호출하고, 생략하면 `/etc/deauth-wips/wipsd.toml`을 사용한다. systemd unit과 개발용 foreground 실행은 모두 같은 `cmd/wipsd --config <path>` 진입점을 사용한다. 환경변수나 Linux 장치 자동 탐색은 설정값을 암묵적으로 덮어쓰지 않는다.

`local` 소스는 사용자 UID를 커널이 전달한 송신자 UID와 대조하고, 정해진 합성 입력만 받아 실제 수집·탐지·이벤트 처리 경로에 전달한다. 기록 디렉터리는 운영 입력과 분리하며 Notification Bridge로 보낼 제목에는 `[TEST]`를 붙인다. [로컬 입력 규격](../packet_capture/local-input.md)을 따른다.

## 출력

- Packet Capture, Detector와 Event Handler가 연결된 실행 중인 `wipsd` 감시 파이프라인
- 정상 종료의 성공 exit code
- 구성 요소 실패 또는 조립 실패의 실패 exit code

공격 기록, 실패 기록과 `NotificationEvent`는 Bootstrap의 직접 출력이 아니라 Bootstrap이 조립한 Event Handler의 출력이다.

## 런타임 조립

Bootstrap은 한 번의 `wipsd` 실행마다 다음 자원을 새로 생성한다.

- Packet Capture 시작 기준의 공용 단조 시계 함수
- Packet Capture에서 Detector로 전달하는 이벤트 큐
- Detector에서 Event Handler로 전달하는 결과 큐
- Packet Capture에서 Event Handler로 전달하는 별도 실패 큐
- 전체 감시 중단을 요청하는 함수와 내부 종료 상태
- Packet Capture, Detector, Detector Worker, Event Handler, Log Writer와 Notification Client 인스턴스

공용 단조 시계는 Packet Capture의 `NormalizedEvent.event_time`과 Detector의 Window 진행에 동일하게 사용한다. 공격 및 실패 기록의 실제 발생 시각은 이 시간축과 분리된 UTC 시각을 사용한다.

## 큐 계약

큐의 전체 구성은 [`runtime-queue-config.schema.json`](../schemas/runtime-queue-config.schema.json)을 따르며 실행 코드는 `src/bootstrap/config.py`의 대응 상수를 사용한다. JSON Schema를 런타임 설정 파일로 읽지 않는다.

| 전달 경로 | 구현 | 크기 | 생산자 대기 | 소비 확인 |
|---|---|---:|---:|---:|
| Packet Capture → Detector | FIFO `queue.Queue` | 1,024건 | 최대 0.25초 | 0.05초 |
| Detector → Event Handler | FIFO `queue.Queue` | 무제한 | timeout 없음 | 0.05초 |
| Packet Capture 실패 → Event Handler | FIFO `queue.SimpleQueue` | 무제한 | timeout 없음 | 0.05초 |

- Packet Capture 이벤트 큐가 0.25초 안에 비워지지 않으면 Packet Capture는 `ComponentFailure` 한 건을 별도 실패 큐로 전달하고 수집을 중단한다.
- Detector 출력 큐는 `DetectionResult | ComponentFailure`를 생성 순서대로 전달한다.
- 각 큐 내부에서는 FIFO를 보장하지만 Detector 출력 큐와 Packet Capture 실패 큐 사이의 전체 순서는 정의하지 않는다.
- Packet Capture 실패가 관찰되면 Detector 출력 큐의 추가 결과보다 먼저 Event Handler의 실패 처리를 수행한다.
- 큐는 하나의 `wipsd` 실행에서만 사용하며 프로세스 재시작 시 새로 생성한다.
- 종료 시 남은 항목을 다음 실행으로 넘기지 않는다.

## 스레드와 실행 순서

Bootstrap은 메인 스레드에서 운영체제 종료 신호와 Event Handler 입력을 처리한다. Packet Capture와 Detector Worker는 각각 하나의 non-daemon 스레드로 실행한다.

시작 순서는 다음과 같다.

1. 공용 시계, 큐와 종료 상태를 생성한다.
2. 각 계층과 외부 자원 어댑터를 생성한다.
3. 운영체제 종료 신호 처리를 등록한다.
4. Detector Worker를 시작한다.
5. Packet Capture를 시작한다.
6. 메인 스레드가 Event Handler 입력을 소비한다.

정상 종료 신호나 구성 요소 실패가 발생하면 Bootstrap은 Packet Capture와 Detector Worker에 협력적 정지를 요청하고 두 스레드를 `join`해 자원 해제를 확인한다. 종료 요청 이후 대기 중인 입력을 추가로 처리하거나 Detector의 미완료 Window를 강제로 확정하지 않는다. 종료 요청은 여러 번 발생해도 같은 종료 절차를 반복하거나 실패하지 않아야 한다.

메인 소비 루프는 Packet Capture와 Detector Worker의 생존 상태를 확인한다. 종료 요청 없이 워커가 끝났고 해당 워커의 `ComponentFailure`가 입력 큐에 없다면 Bootstrap 조립 실패로 처리하고, 나머지 워커를 정지한 뒤 실패 exit code로 종료한다.

CPU 할당, 실제 스레드 실행 순서, 우선순위, affinity와 time slice는 Linux 스케줄러에 맡긴다. 프로세스의 강제 종료 제한시간, 실패 후 재시작과 재시도 제한은 systemd가 관리한다.

## 실패와 종료

- Packet Capture 또는 Detector의 `ComponentFailure`는 Event Handler에 전달한다.
- Event Handler가 실패 기록과 감시 중단 알림 처리를 마친 뒤 Bootstrap의 종료 요청 함수를 호출한다.
- 구성 요소 실패로 종료하면 실패 exit code를 반환해 systemd가 서비스 실패를 식별할 수 있게 한다.
- `SIGINT` 또는 `SIGTERM`에 따른 정상 정지는 성공 exit code를 반환한다.
- 설정 로드·검증 또는 Event Handler가 수용하기 전 Bootstrap의 조립 자체가 실패하면 표준 오류로 원인을 제공하고 실패 exit code로 종료한다.
- 정상·실패 종료 모두 캡처 소켓과 워커 스레드를 남기지 않는다.

## 디버깅과 검증

각 계층의 기능 요구사항은 독립적으로 검증한다. Bootstrap은 완성된 `wipsd` 실행 프로그램에 입력을 제공하고 기록, 알림, 프로세스 상태와 exit code처럼 외부에서 관찰할 수 있는 결과를 확인하는 유스케이스 기반 블랙박스 테스트로 검증한다.

패킷 입력부터 Event Handler 반응까지의 블랙박스 경계, 입력 시나리오와 합격 기준은 [`wipsd` 감시 파이프라인 블랙박스 테스트 명세](pipeline-black-box-testing.md)에서 정의한다.

개발 환경의 foreground 실행과 제품 환경의 systemd 실행은 같은 진입점과 조립 경로를 사용한다. 디버그 실행은 관찰 정보를 추가할 수 있지만 계층 연결, 탐지 규칙이나 종료 동작을 변경하지 않는다.
