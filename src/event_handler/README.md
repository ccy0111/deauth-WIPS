# Event Handler

탐지 결과와 구성요소 장애를 받아 로그·알림을 처리한다. 탐지 판정은 하지 않으며 알림과 감시 중단 동작은 콜백으로 전달받는다.

- `ATTACK`은 `(source_id, group_key)`별로 한 번만 기록하고 알린다. `NORMAL` 또는 `WARNING`이 오면 중복 방지 상태를 초기화한다.
- 구성요소 장애는 실패 로그와 알림을 시도하고 감시 중단을 요청한다.
- 로그는 생성자에서 지정한 디렉터리에 JSON Lines 형식으로 저장한다: `attacks.jsonl`, `failures.jsonl`.
- 탐지 결과와 장애 입력은 각각 `handler.py`에서 사용하는 속성을 제공해야 한다.