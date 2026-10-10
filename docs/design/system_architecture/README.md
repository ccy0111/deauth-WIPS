# 시스템 아키텍처

해당 디렉토리는 Linux 환경에서 동작하는 WIPS의 구성과 계층 간 상호작용을 기록한다.

- [`summary.md`](summary.md): 전체 구조, 용어, 계층별 역할과 상호작용
- [`bootstrap/bootstrap.md`](bootstrap/bootstrap.md): `wipsd` 구성, 런타임 큐, 스레드와 생명주기 요구사항
- [`bootstrap/pipeline-black-box-testing.md`](bootstrap/pipeline-black-box-testing.md): 패킷 입력부터 기록·알림·프로세스 상태까지의 `wipsd` 블랙박스 테스트 명세
- [`packet_capture/packet_capture.md`](packet_capture/packet_capture.md): 패킷 수집 계층의 기능과 입·출력
- [`packet_capture/kali-vmware-runtime.md`](packet_capture/kali-vmware-runtime.md): macOS 개발, VMware 공유 폴더를 통한 Kali 배치와 백그라운드 수집 설계안
- [`detector/detector.md`](detector/detector.md): 탐지 계층의 기능, 입·출력과 Window 시간 진행
- [`event_handler/event_handler.md`](event_handler/event_handler.md): 기록, 알림과 종료를 처리하는 계층의 기능과 입·출력
- [`notification_bridge/notification_bridge.md`](notification_bridge/notification_bridge.md): 시스템 데몬의 알림 이벤트를 사용자 session bus의 Freedesktop 알림 호출로 변환하는 어댑터
- [`notification_bridge/testing.md`](notification_bridge/testing.md): Bridge의 격리 컴포넌트, private D-Bus 블랙박스와 실제 사용자 세션 통합 검증 요구사항
- [`desktop_app/desktop_app.md`](desktop_app/desktop_app.md): 사용자 프로그램 계층의 기능과 입·출력
- `schemas/`: 데몬 내부, 사용자 세션 및 파일 저장 경계에서 공유되는 데이터 구조와 `wipsd` 런타임 큐 구성

`schemas/normalized-event.schema.json`과 `schemas/detection-result.schema.json`은 실시간 WIPS의 Packet Capture, Detector와 Event Handler가 공유하는 자료구조를 정의한다.
`schemas/attack-record.schema.json`은 Event Handler가 파일로 기록하고 Desktop App이 읽는 확정 공격 자료구조를 정의한다.
`schemas/notification-event.schema.json`은 Event Handler와 Notification Bridge가 Unix socket 경계에서 공유하는 알림 내용과 wire framing을 정의한다.
`schemas/runtime-queue-config.schema.json`은 Bootstrap이 생성하는 프로세스 내부 FIFO 큐의 크기, 대기 조건과 Event Handler 입력 처리 순서를 정의한다.
