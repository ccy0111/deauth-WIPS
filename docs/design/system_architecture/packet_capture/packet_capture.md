# Packet Capture 기능 명세

## 계층별 역할

Packet Capture는 Linux 무선 인터페이스의 패킷을 읽고 Deauthentication 탐지에 필요한 정보를 `NormalizedEvent`로 변환하는 입력 계층이다. 캡처 세션과 이벤트 순서를 관리하며 패킷 수집 또는 정규화를 지속할 수 없는 상황을 `ComponentFailure`로 전달한다.

macOS에서 개발한 코드를 VMware 공유 폴더로 Kali Linux에 전달하고 지속 실행하는 방안은 [개발 환경과 백그라운드 실행 설계안](kali-vmware-runtime.md)에 정리한다.

## 입력

- Linux 무선 인터페이스가 제공하는 원시 패킷 스트림

## 출력

- 패킷 한 건에서 탐지 필드를 추출한 `NormalizedEvent`
- 패킷 수집 또는 정규화를 지속할 수 없음을 나타내는 `ComponentFailure`

## 이벤트 시간과 순서

- `event_time`은 시스템의 실제 날짜·시각과 분리된 단조 증가 시계의 초 단위 값이다.
- 같은 캡처 세션의 이벤트는 Packet Capture가 큐에 넣은 순서대로 Detector에 전달된다.
- 같은 `event_time`을 가진 이벤트의 순서는 큐의 FIFO 순서와 `source_record_id`로 표현된다.
- 패킷이 관찰되지 않는 시간은 정상적인 입력 대기 상태로 표현된다.
- 무선 인터페이스가 사라지거나 캡처 기능이 오류로 중단되어 이후 패킷을 읽을 수 없는 상태는 `ComponentFailure`가 발생하는 상황으로 표현된다.

## 현재 구현과 검증

- 구현: [`src/packet_capture/`](../../../../src/packet_capture/README.md). `PacketCapture` 스레드는 외부에서 주입한 공용 시계와 크기가 제한된 이벤트 큐를 사용한다. 오류는 별도 실패 큐로 전달한다.
- 독립 검증: [`tools/packet_capture_validator/validate.py`](../../../../tools/packet_capture_validator/validate.py). Detector 대신 테스트 소비자를 연결해 건수만 출력한다. 제품 CLI가 아니며 실제 공격 판정과 알림은 연결하지 않는다.
- 필터: 기본값 `management`는 모든 관리 프레임, `disconnect`는 Deauth·Disassoc, `deauth`는 Deauth(type=0, subtype=12)만 전달한다. 프로젝트에서 정의한 옵션이며 재전송은 제거하지 않는다. 최종 Detector 연결 시 담당자와 전달 범위를 확정한다.
- 자원 관리: 캡처 소켓을 유지하며 한 건씩 처리한다. [런타임 큐 구성](../schemas/runtime-queue-config.schema.json)에 따라 이벤트 큐 용량은 1,024건, 넣기 대기 시간은 0.25초로 제한한다. 선택적 PCAP 저장량에도 상한을 두고 SIGINT·SIGTERM으로 정지할 수 있다.
- 재현: [합성·Kali·airodump-ng·백그라운드 테스트 안내](../../../../tools/packet_capture_validator/README.md).
