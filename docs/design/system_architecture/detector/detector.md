# Detector 기능 명세

## 계층별 역할

Detector는 `NormalizedEvent`를 시간 순서로 처리하고 겹치는 Window를 구성해 Deauthentication burst의 점수와 Window 상태를 판정하는 계층이다. 완료된 Window의 판단 결과를 `DetectionResult`로 전달하며 탐지 처리를 지속할 수 없는 상황을 `ComponentFailure`로 전달한다. `ATTACK` 상태는 Event Handler가 실제 공격과 알림 시점을 판단할 때 사용하는 공격 후보를 나타낸다.

## 입력

- Packet Capture가 생성한 `NormalizedEvent`
- Window 완료 여부를 판단하는 단조 증가 시계

## 출력

- 완료된 Window와 BSSID 그룹별 `DetectionResult`
- 탐지 처리를 지속할 수 없음을 나타내는 `ComponentFailure`

## Window 시간 진행

- 캡처 세션의 첫 `NormalizedEvent.event_time`이 첫 Window의 시작 시각이 된다.
- 이후 Window는 고정된 `window_stride` 간격으로 시작하며 각 Window의 길이는 `window_size`로 표현된다.
- 이벤트 포함 범위는 `window_start <= event_time <= window_end`인 양끝 포함 구간이다.
- 단조 증가하는 현재 시각이 `window_end`를 지난 Window부터 결과가 확정된다.
- 새로운 패킷이 없는 동안에도 이미 이벤트가 하나 이상 들어 있는 Window는 종료 시각이 지나면 확정된다.
- 이벤트가 하나도 없는 Window는 `DetectionResult`를 생성하지 않는다.
- 실행 중인 캡처 세션에는 마지막 Window를 별도로 만들거나 확정하는 절차가 존재하지 않는다.

## 이벤트 순서와 예외 상황

- 같은 시각의 이벤트는 입력 큐의 FIFO 순서로 처리된다.
- 이미 확정된 Window의 시간 범위에 늦게 도착한 이벤트는 판정에 반영되지 않는다.
- 시스템의 실제 날짜·시각 변경은 `event_time`과 Window 진행에 영향을 주지 않는다.
- 데몬 종료 시 아직 종료 시각에 도달하지 않은 Window의 상태는 폐기된다.
- 패킷이 잠시 관찰되지 않는 상황은 Detector 실패로 표현되지 않는다.
