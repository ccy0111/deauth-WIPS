# Packet Capture 기능 명세

## 계층별 역할

Packet Capture는 Linux 무선 인터페이스의 패킷을 읽고 Deauthentication 탐지에 필요한 정보를 `NormalizedEvent`로 변환하는 입력 계층이다. 캡처 세션과 이벤트 순서를 관리하며 패킷 수집 또는 정규화를 지속할 수 없는 상황을 `ComponentFailure`로 전달한다.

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
