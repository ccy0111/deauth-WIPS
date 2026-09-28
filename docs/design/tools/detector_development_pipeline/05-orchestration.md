# 5. Orchestration Capsule 계층

## 입력

- AWID3 가공 데이터셋 경로
- `assignment.csv`
- 코드에 정의된 파라미터 탐색 목록
- 실험 결과를 저장할 디렉터리

## 출력

- 각 단계에서 실행한 후보의 `EvaluationResult`
- 후보 비교 결과
- 선택된 최종 `DetectorParams`
- 선택된 설정의 test 평가 결과

## 주요 기능

- Input 계층을 호출해 validation과 test 데이터를 준비하는 기능을 담당한다.
- 각 단계에서 탐색할 유효한 파라미터 조합을 만드는 기능을 담당한다.
- 각 조합에 대해 Detector와 Evaluator를 순차적으로 실행하는 기능을 담당한다.
- 각 반복의 설정과 평가 결과를 Feedback 계층에 전달하는 기능을 담당한다.
- validation 결과에서 최적 설정을 선택하고, 선택된 설정을 test 데이터에서 한 번 평가하는 기능을 담당한다.
- 한 번의 실행으로 파라미터 탐색부터 최종 test 결과 저장까지 완료하는 기능을 담당한다.

## 탐색 파라미터

Orchestration Capsule은 아래 후보 값을 코드의 탐색 목록으로 가지고 조합한다. 각 후보는 하나의 `DetectorParams`로 묶어 Detector Core에 전달한다.

| 파라미터 | 타입 | 기능 | 후보 값 | 단위 |
|---|---|---|---|---|
| `window_size` | `float` | 한 번의 규칙 계산에 포함할 시간 범위 | 아래 Window 조합 표 참조 | 초 |
| `window_stride` | `float` | 다음 Window를 시작하는 시간 간격 | 아래 Window 조합 표 참조 | 초 |
| `deauth_count_threshold` | `int` | Burst 점수가 1.0에 도달하는 Deauthentication 프레임 수 | `3`, `5`, `8`, `10`, `15`, `20` | 프레임 |
| `burst_gap_seconds` | `float` | 인접한 Deauthentication 프레임을 같은 burst로 묶는 최대 시간 간격 | `0.1`, `0.25`, `0.5`, `1`, `2` | 초 |
| `warning_threshold` | `float` | `WARNING` 판정이 시작되는 최소 점수 | `0.3`, `0.4`, `0.5`, `0.6`, `0.7` | 0~1 점수 |
| `attack_threshold` | `float` | 전역 집계에 포함할 `ATTACK` 후보의 최소 점수 | `0.6`, `0.7`, `0.8`, `0.9` | 0~1 점수 |
| `attack_count_threshold` | `int` | 같은 `source_id`에서 최근 1초 안에 필요한 ATTACK 후보 수 | `1`, `2`, `3`, `5` | 후보 개수 |

`window_size`와 `window_stride`는 각각의 후보를 무작정 곱하지 않고 다음 조합만 사용한다.

| `window_size` | `window_stride` | 겹침 |
|---:|---:|---:|
| `0.25` | `0.125` | 50% |
| `0.5` | `0.25` | 50% |
| `0.5` | `0.5` | 없음 |
| `1` | `0.5` | 50% |
| `1` | `1` | 없음 |
| `2` | `1` | 50% |
| `2` | `2` | 없음 |
| `5` | `1` | 80% |
| `5` | `2.5` | 50% |
| `10` | `5` | 50% |

## 유효 조합 검사

Orchestration Capsule은 생성한 조합을 Detector Core에 전달하기 전에 다음 조건을 모두 검사한다. 하나라도 만족하지 않으면 그 조합은 실행하지 않는다.

| 검사 조건 | 확인하는 내용 |
|---|---|
| `window_stride <= window_size` | Window 사이에 관찰되지 않는 시간 공백이 없는가 |
| `warning_threshold < attack_threshold` | `NORMAL`, `WARNING`, `ATTACK` 후보의 점수 구간이 올바른가 |
| `burst_gap_seconds <= window_size` | burst 간격을 하나의 Window 안에서 관찰할 수 있는가 |
| `attack_count_threshold >= 1` | 공격 확정에 필요한 ATTACK 후보 수가 유효한가 |

## 단계별 탐색

| 단계 | 변경하는 파라미터 | 고정하는 값 |
|---:|---|---|
| 1 | `window_size`, `window_stride`, `deauth_count_threshold`, `burst_gap_seconds` | `warning_threshold=0.5`, `attack_threshold=0.8`, `attack_count_threshold=1` |
| 2 | `warning_threshold`, `attack_threshold` | Stage 1 상위 5개 조합과 `attack_count_threshold=1` |
| 3 | `attack_count_threshold` | Stage 2 상위 3개 조합 |

Stage 1은 상위 5개, Stage 2는 상위 3개를 다음 단계로 넘기고 Stage 3에서 최종 1개를 선택한다. 최종 파라미터 조합만 test 데이터에서 한 번 평가한다.

`attack_count_window_seconds`는 `1.0`초로 고정하며 Grid에 포함하지 않는다. 실제 운영에서 알림이 지나치게 많거나 공격 알림이 늦는 경험을 바탕으로 조정할 제품 설정이다.
