# 4. Feedback 계층

## 입력

- 후보별 `EvaluationResult`

## 출력

- 후보별 평가 기록
- 평가 지표로 정렬된 후보 목록
- 다음 단계로 넘길 상위 후보
- 최종 선택된 `DetectorParams`

## 주요 기능

- 각 `EvaluationResult`를 후보별 JSON으로 저장하는 기능을 담당한다.
- 모든 Stage에서 같은 평가 기준으로 후보를 비교하는 기능을 담당한다.
- 평가 결과를 사람이 확인할 수 있는 정렬된 형태로 정리하는 기능을 담당한다.
- Stage별 통과 개수에 맞춰 다음 단계 후보 또는 최종 `DetectorParams`를 선택하는 기능을 담당한다.

## 후보 평가 기준

모든 Stage에서 다음 순서로 후보를 정렬한다. 앞선 기준의 값이 같은 경우에만 다음 기준을 사용한다.

| 순서 | 기준 | 정렬 방향 | 의미 |
|---:|---|---|---|
| 1 | `f1` | 높은 값 우선 | 탐지 성공과 오탐의 균형이 좋은 후보를 우선한다. |
| 2 | `recall` | 높은 값 우선 | 같은 F1이면 실제 공격을 덜 놓치는 후보를 우선한다. |
| 3 | 후보 번호 | 낮은 번호 우선 | 두 지표가 같을 때 결과를 항상 동일하게 선택한다. |

`null`인 지표는 해당 정렬 기준에서 가장 낮은 순위로 처리한다. TP, TN, FP, FN, `precision`, `evaluated_windows`, `warning_count`, `warning_rate`는 결과 확인과 디버깅에 사용하며 별도의 정렬 기준으로 중복 사용하지 않는다.

## Stage별 통과 개수

| Stage | 평가 후보 | 다음 단계로 넘기는 후보 |
|---:|---|---:|
| 1 | 유효한 Window·burst 조합 | 상위 5개 |
| 2 | Stage 1의 5개 후보와 유효한 상태 임계값 조합 | 상위 3개 |
| 3 | Stage 2의 3개 후보와 ATTACK 후보 수 기준 조합 | 최종 1개 |

Stage 1은 246개, Stage 2는 85개, Stage 3은 12개 후보를 평가하므로 전체 탐색은 총 343회 실행한다.

## 결과 저장 구조

각 후보는 실행 순서대로 번호를 붙여 하나의 `EvaluationResult` JSON으로 저장한다. 후보 파일 안에 `detector_params`가 있으므로 파일명에 파라미터나 해시를 넣지 않는다.

```text
tuning-result/
├── stage-01-window-and-burst/
│   ├── candidates/
│   │   ├── candidate-0001.json
│   │   ├── candidate-0002.json
│   │   └── ...
│   └── selected.json
├── stage-02-thresholds/
│   ├── candidates/
│   │   └── ...
│   └── selected.json
├── stage-03-attack-count/
│   ├── candidates/
│   │   └── ...
│   └── selected.json
└── final-test.json
```

| 경로 | 저장 내용 |
|---|---|
| `stage-01-window-and-burst/` | Window와 burst 관련 파라미터 후보의 validation 결과 |
| `stage-02-thresholds/` | Stage 1 상위 5개 조합에서 실행한 상태 임계값 후보의 validation 결과 |
| `stage-03-attack-count/` | Stage 2 상위 3개 조합에서 실행한 ATTACK 후보 수 기준의 validation 결과 |
| `candidates/candidate-NNNN.json` | 후보 하나의 `detector_params`와 평가 지표 |
| `selected.json` | 해당 단계에서 통과한 5개, 3개 또는 최종 1개의 `EvaluationResult` 목록 |
| `final-test.json` | 세 단계에서 선택된 최종 파라미터의 test 평가 결과 |
