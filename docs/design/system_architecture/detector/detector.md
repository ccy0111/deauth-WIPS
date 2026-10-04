# Detector 기능 명세

## 계층별 역할

Detector는 `NormalizedEvent`를 시간 순서로 처리하고 겹치는 Window를 구성해 Deauthentication burst의 점수와 Window 상태를 판정하는 계층이다. 완료된 Window의 판단 결과를 `DetectionResult`로 전달하며 탐지 처리를 지속할 수 없는 상황을 `ComponentFailure`로 전달한다. `ATTACK` 상태는 Event Handler가 실제 공격과 알림 시점을 판단할 때 사용하는 공격 후보를 나타낸다.

## 입력

- Packet Capture가 생성한 `NormalizedEvent`
- Window 완료 여부를 판단하는 단조 증가 시계

## 출력

- 완료된 Window와 BSSID 그룹별 `DetectionResult`
- 탐지 처리를 지속할 수 없음을 나타내는 `ComponentFailure`

## 탐지 규칙과 파라미터

- `frame_type == 0`, `frame_subtype == 12`인 이벤트를 Deauthentication 프레임으로 판정한다.
- BSSID가 없는 이벤트의 `group_key`는 공용 값 `<missing>`으로 표현한다.
- 각 Window와 BSSID 그룹 안에서 `(sa, da, bssid, sequence_number)`가 앞서 등장했고 현재 프레임의 `retry`가 `True`이면 중복으로 제거한다. 서명 필드 중 하나라도 `None`이면 제거하지 않는다.
- 중복 제거 후 인접 프레임의 시간 차이가 `burst_gap_seconds` 이하이면 같은 burst로 묶는다.
- 가장 큰 burst를 사용해 `score = min(maximum_burst_count / deauth_count_threshold, 1.0)`을 계산한다.
- `score < warning_threshold`이면 `NORMAL`, `warning_threshold <= score < attack_threshold`이면 `WARNING`, `score >= attack_threshold`이면 `ATTACK` 후보로 판정한다.
- Window에 등장했지만 Deauthentication 프레임이 없는 BSSID 그룹도 0점의 `NORMAL` 결과를 생성한다.
- 후보 개수 집계, 시스템 공격 상태 확정과 복귀, 기록 및 알림은 Event Handler가 담당한다. Detector는 `attack_count_threshold`를 사용하지 않는다.

Detector는 `contracts/params.py`의 현재 튜닝값을 생성 시 검증하고 불변 스냅샷으로 보관한다. 하나의 실행 중에는 같은 파라미터를 모든 Window에 적용하며, 재튜닝된 값은 새 캡처 세션과 Detector 인스턴스를 시작할 때 반영한다. 운영 Detector는 `tools/`를 런타임 의존성으로 사용하지 않는다.

## 공개 인터페이스와 실행 책임

- `Detector(monotonic_clock)`에는 Packet Capture의 `NormalizedEvent.event_time` 생성에 사용한 것과 동일한 캡처 기준 단조 시계를 전달한다.
- `process_event(event)`는 FIFO 이벤트 하나를 처리하고 완료된 `DetectionResult | ComponentFailure`를 순서대로 반환한다.
- `advance_time()`은 입력 큐에 도착한 이벤트를 처리한 뒤 호출하며, 패킷이 없는 동안에도 공유 시계에 따라 Window를 완료한다.
- `close()`는 아직 완료되지 않은 Window를 폐기하며 마지막 Window를 강제로 확정하지 않는다. 중복 호출을 허용한다.
- 종료 이후 `process_event()` 또는 `advance_time()`을 호출하면 `RuntimeError`가 발생한다.
- `DetectorWorker`는 하나의 Detector를 소유하는 단일 FIFO 소비 루프다. Bootstrap이 [런타임 큐 구성](../schemas/runtime-queue-config.schema.json)에 따라 스레드, 입력 큐와 무제한 출력 큐를 생성하고 Worker의 시작·중단·join을 관리한다.
- Worker는 처리한 입력마다 `task_done()`을 호출하고 입력 timeout에는 `advance_time()`을 호출한다. 정상 종료 시 대기 중인 입력을 추가 처리하거나 미완료 Window를 flush하지 않는다.
- Packet Capture 연결, Event Handler 실행과 프로세스 종료 조립은 Bootstrap의 책임이다.

## Window 시간 진행

- 캡처 세션의 첫 `NormalizedEvent.event_time`이 첫 Window의 시작 시각이 된다.
- 이후 Window는 고정된 `window_stride` 간격으로 시작하며 각 Window의 길이는 `window_size`로 표현된다.
- 이벤트 포함 범위는 `window_start <= event_time <= window_end`인 양끝 포함 구간이다.
- 단조 증가하는 현재 시각이 `window_end`를 지난 Window부터 결과가 확정된다.
- 새로운 패킷이 없는 동안에도 이미 이벤트가 하나 이상 들어 있는 Window는 종료 시각이 지나면 확정된다.
- 이벤트가 하나도 없는 Window는 `DetectionResult`를 생성하지 않는다.
- 실행 중인 캡처 세션에는 마지막 Window를 별도로 만들거나 확정하는 절차가 존재하지 않는다.
- 각 `source_id`의 Window는 첫 번째로 수신한 이벤트를 기준으로 `anchor + index * window_stride`에서 시작한다.
- 입력 처리 중에는 해당 이벤트의 `event_time`까지 Window 시간을 진행한다. 큐가 비면 실제 공유 단조 시각까지 진행한다.
- 처리 대기 중인 정상 이벤트를 늦은 이벤트로 오인하지 않도록, 개별 이벤트 처리 시 실제 처리 시각까지 강제로 진행하지 않는다.
- 이미 확정된 Window는 다시 열지 않는다. 늦게 도착한 이벤트는 아직 열려 있고 해당 이벤트 시각을 포함하는 Window에만 반영한다.
- 최초 기준점보다 이른 늦은 이벤트가 도착해도 Capture Session의 Window 기준점은 변경하지 않는다.
- 출력은 Window 종료 시각 순서로 제공한다. 종료 시각이 같으면 source의 최초 입력 순서를 유지하고, 같은 Window에서는 BSSID의 최초 등장 순서를 유지한다.

## 이벤트 순서와 예외 상황

- 같은 시각의 이벤트는 입력 큐의 FIFO 순서로 처리된다.
- 이미 확정된 Window의 시간 범위에 늦게 도착한 이벤트는 판정에 반영되지 않는다.
- 시스템의 실제 날짜·시각 변경은 `event_time`과 Window 진행에 영향을 주지 않는다.
- 데몬 종료 시 아직 종료 시각에 도달하지 않은 Window의 상태는 폐기된다.
- 패킷이 잠시 관찰되지 않는 상황은 Detector 실패로 표현되지 않는다.
- `source_record_id`는 시간 정렬 키로 사용하지 않는다. 같은 시각의 이벤트는 입력 FIFO를 유지하며, 늦게 도착했지만 열린 Window에 포함되는 이벤트는 안정적인 시간순으로 판정한다.
- 공유 시계가 역행하거나 유한한 숫자가 아니거나, 입력 또는 판정 과정에서 복구할 수 없는 예외가 발생하면 UTC 발생 시각을 포함한 `ComponentFailure(source=DETECTOR)`를 한 번 생성하고 Detector를 닫는다.
- 이벤트 시각이 공유 단조 시계보다 미래이면 시간축 계약 위반으로 처리한다.
- 생성 시 전달된 설정이나 인자가 잘못된 경우에는 생성 호출자에게 예외를 반환한다.
- Worker의 출력 큐 오류로 실패 이벤트도 전달할 수 없으면 예외를 Worker 소유 스레드로 전파한다.
