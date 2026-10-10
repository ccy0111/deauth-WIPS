# contracts

Packet Capture, Detector, Event Handler, Desktop App과 Notification Bridge가 공유하는 불변 데이터 모델과 파일 저장 위치를 제공한다. 각 계층은 다른 계층의 내부 구현 대신 이 패키지의 공개 인터페이스를 사용한다.

| 모델 | 생산자 | 소비자 |
|---|---|---|
| `NormalizedEvent` | Packet Capture | Detector |
| `DetectionResult` | Detector | Event Handler |
| `ComponentFailure` | Packet Capture, Detector | Event Handler |
| `NotificationEvent` | Event Handler | Notification Bridge |
| `AttackRecord` | Event Handler | Desktop App |

`ATTACK_RECORD_DIRECTORY`는 공격 기록의 공유 위치를, `FAILURE_RECORD_DIRECTORY`는 개발자용 감시 실패 기록 위치를 나타낸다. 공격 기록은 Desktop App에 읽기 권한이 제공되며 감시 실패 기록은 해당 권한 범위에 포함되지 않는다.

`encode_attack_record()`와 `decode_attack_record()`는 Event Handler와 Desktop App이 같은 JSON 표현을 사용하게 한다. 실패 기록에는 대응하는 `encode_component_failure()`와 `decode_component_failure()`가 제공된다.

`encode_notification_event()`와 `decode_notification_event()`는 Event Handler와 Notification Bridge가 같은 JSON 객체 표현을 사용하게 한다. 함수는 socket framing을 포함하지 않는 compact JSON 문자열을 다룬다. 송신자는 UTF-8 JSON 뒤에 LF 한 바이트를 붙여 연결 한 번에 이벤트 한 건을 보내고 연결을 닫는다. 수신자는 EOF까지 읽은 전체 입력이 정확히 `JSON + LF`인지 확인한다. 전체 크기는 LF를 포함해 `NOTIFICATION_MAX_MESSAGE_SIZE_BYTES`를 넘을 수 없다.

`MISSING_GROUP_KEY`는 BSSID가 없는 탐지 그룹의 공통 표현이며, `WIPSD_SYSTEMD_UNIT`은 Desktop App과 서비스 설치 영역이 참조하는 systemd unit 이름이다. `notification_socket_path()`는 Event Handler와 Notification Bridge가 같은 사용자 세션의 Unix socket 위치를 계산하고 `NOTIFICATION_MAX_MESSAGE_SIZE_BYTES`는 양쪽이 공유하는 wire message 크기 상한이다.

`params.py`는 파라미터 튜닝에서 선택된 현재 탐지값과 Event Handler의 상태 전이 시간값을 Detector와 Event Handler가 함께 참조하도록 제공한다. 이 값들은 실행 시 선택하는 환경 설정이 아니라 제품 버전에 포함되는 단일 원본이다. 추가 데이터셋의 튜닝으로 값이 변경되면 코드와 함께 새 제품 버전으로 배포하며 실행 중에는 변경하지 않는다.

자료구조의 필드와 제약은 [`docs/design/system_architecture/schemas/`](../../docs/design/system_architecture/schemas/)에 정의된다. 데몬 내부 상호작용 모델은 Python 객체로 전달되며, `AttackRecord`와 파일로 보존하는 `ComponentFailure`는 각각 독립된 JSON 파일로 직렬화된다.
