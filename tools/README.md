# tools

실제 WIDS 서비스에 편입할 모듈을 독립적으로 설계·구현하고 검증하는 개발 작업 공간이다. 일회성 스크립트를 모아 두는 장소가 아니며, 각 하위 디렉터리는 하나의 명확한 책임과 공개 입·출력 계약을 가진 완결된 개발 모듈로 구성한다.

## 디렉터리 원칙

- 모듈마다 별도 디렉터리와 `README.md`를 둔다.
- 다른 모듈의 내부 구현보다 공개 자료구조와 파일 계약에 의존한다.
- 실행 진입점, 오류 처리, 재현 방법과 단위 테스트를 함께 작성한다.
- 실험용 임계값, 데이터 경로와 정답 라벨을 서비스 핵심 로직에 고정하지 않는다.
- 서비스 인터페이스가 확정된 모듈만 `src/`로 승격한다.

## 현재 개발 모듈

공용 Python 의존성은 루트 `requirements.txt`로 관리한다. 저장소 루트에서 `.venv/bin/python -m pip install -r requirements.txt`로 설치한다. 가상환경과 개인 추가 의존성 파일은 로컬에서 관리한다.

| 디렉터리 | 책임 | 서비스 편입 후보 |
|---|---|---|
| `data_generator/` | 원본 메타데이터에서 재현 가능한 데이터 분할 명세 생성 | 학습·검증 데이터 준비 도구 |
| `detector_validator/` | 실시간 Window와 탐지 규칙의 명세 일치 검증 | Detector 명세 회귀 검증 도구 |
| `detector_parameter_tuner/` | 탐지 입력, 규칙 실행, 평가, 피드백과 전체 튜닝 실행 연결 | WIDS 탐지 코어 및 오프라인 파라미터 튜너 |
| `event_handler_validator/` | 공격 상태 전이와 이벤트별 기록·알림·종료 동작 검증 | Event Handler 명세 회귀 검증 도구 |
| `wifi_monitor_validator/` | 합성 패킷과 임시 PCAP으로 Wi-Fi 패킷 모니터 동작 검증 | 패킷 수집·파싱 경로 검증 도구 |
| `packet_capture_validator/` | 공용 이벤트 정규화, 큐·실패·종료와 PCAP 입출력 검증 | 서비스용 Packet Capture 검증 도구 |
| `test_packet_source/` | 예약된 원시 802.11 프레임과 제어된 입력 실패 제공 | `wipsd` 파이프라인 블랙박스 테스트 입력 도구 |
| [`demo_packet_stream/`](demo_packet_stream/) | 로컬 테스트 채널에 합성 패킷을 전달하는 CLI | 독립 설치용 `deauth-wips-mock-streamer` 패키지 |
| `fake_dbus_notification_service/` | private session bus에서 Freedesktop 알림 서비스를 모사하고 `Notify` 호출 기록·실패를 제공 | Notification Bridge 블랙박스 테스트 출력 도구 |
