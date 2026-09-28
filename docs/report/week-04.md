# 4주차 - 탐지 규칙 개발 및 하이퍼 파라미터 탐색

## 1. 목표

실제 시스템에서 동작할 Deauthentication 공격 탐지기의 규칙을 개발하고, 여러 하이퍼 파라미터 조합을 탐색해 성능이 좋은 설정을 선택한다.

## 2. 탐지기 개발 아키텍쳐

| 계층 | 역할 |
|---|---|
| Input | AWID3 데이터를 탐지용 이벤트와 평가용 정답으로 변환 |
| Detector | 시간 Window별로 탐지 규칙을 실행하고 `NORMAL`, `WARNING`, `ATTACK` 상태를 생성 |
| Evaluator | 탐지 결과와 정답을 비교해 후보의 성능을 계산 |
| Feedback | 후보별 평가 결과를 저장하고 다음 Stage로 넘길 후보를 선택 |
| Orchestration Capsule | 네 계층을 순서대로 반복 실행하고 최종 설정을 test 데이터에서 평가하는 역할 |

## 3. 탐지 규칙과 튜닝 파라미터

탐지기는 Window 안의 Deauthentication 프레임을 짧은 시간 간격의 burst로 묶고, 가장 큰 burst의 크기로 공격 점수를 계산한다. 이 점수를 임계값에 따라 상태로 구분한 뒤, 최근 1초 동안 발생한 ATTACK 후보 수로 최종 공격 상태를 확정한다.

| 구분 | 파라미터 | 의미 |
|---|---|---|
| Window | `window_size` | 한 번에 관찰하는 시간 범위 |
| Window | `window_stride` | 다음 Window로 이동하는 시간 간격 |
| Burst | `deauth_count_threshold` | burst 점수가 최댓값에 도달하는 Deauthentication 프레임 수 |
| Burst | `burst_gap_seconds` | 인접 프레임을 같은 burst로 묶는 최대 시간 간격 |
| 상태 판정 | `warning_threshold` | WARNING 상태가 시작되는 점수 |
| 상태 판정 | `attack_threshold` | ATTACK 후보가 시작되는 점수 |
| 공격 확정 | `attack_count_threshold` | 최근 1초 안에 최종 ATTACK 판정에 필요한 후보 수 |

## 4. 검증과 후보 선택

검증기는 Window별 탐지 상태와 GroundTruth를 비교해 혼동행렬과 평가 지표를 계산한다. 후보 순위는 다음 기준을 차례대로 적용했다.

| 순위 | 평가 기준 | 선택 방향 |
|---:|---|---|
| 1 | F1 | 높은 값 우선 |
| 2 | Recall | 높은 값 우선 |
| 3 | 후보 번호 | 앞서 실행된 후보 우선 |

Precision, TP, TN, FP, FN과 WARNING 비율은 결과 확인과 디버깅에 사용했다.

## 5. 휴리스틱 탐색과 결과 저장

전체 조합을 한 번에 탐색하지 않고 다음 세 Stage로 나누었다.

| Stage | 탐색 대상 | 선택 결과 |
|---:|---|---:|
| 1 | Window와 burst 파라미터 | 상위 5개 |
| 2 | WARNING과 ATTACK 임계값 | 상위 3개 |
| 3 | ATTACK 후보 수 기준 | 최종 1개 |

후보와 선택 결과는 다음 구조로 유지한다.

```text
tools/detector_development_pipeline/tuning-result/
├── stage-01-window-and-burst/
│   ├── candidates/
│   └── selected.json
├── stage-02-thresholds/
│   ├── candidates/
│   └── selected.json
├── stage-03-attack-count/
│   ├── candidates/
│   └── selected.json
└── final-test.json
```

## 6. 수행 결과

최종 선택된 파라미터는 다음과 같다.

| 파라미터 | 선택값 |
|---|---:|
| `window_size` | 0.5초 |
| `window_stride` | 0.25초 |
| `deauth_count_threshold` | 3 |
| `burst_gap_seconds` | 0.1초 |
| `warning_threshold` | 0.3 |
| `attack_threshold` | 0.6 |
| `attack_count_threshold` | 1 |

선택된 조합을 test 데이터에 한 번 적용한 결과는 다음과 같다.

| TP | TN | FP | FN | Precision | Recall | F1 |
|---:|---:|---:|---:|---:|---:|---:|
| 109 | 927 | 0 | 0 | 1.0 | 1.0 | 1.0 |

총 1,036개 Window에서 공격 Window 109개를 모두 찾았고, 정상 Window 927개를 공격으로 잘못 판단하지 않았다.

## 7. 결론

이번 결과만 보면 선택된 규칙과 파라미터 조합은 AWID3 test 데이터에서 Deauthentication 공격을 매우 잘 구분했다. 실제 탐지기에 적용할 첫 번째 기본 설정으로 사용하기에 충분한 결과라고 판단한다.

다만 여러 후보가 동일한 최고 점수를 기록했으므로, 선택된 숫자들이 유일한 최적값이라기보다는 성능이 좋은 넓은 후보군 중 하나라고 보는 편이 정확하다. 

또한 학습용 데이터 셋에 데이터 불균형이 많았기에, 추가적인 데이터셋으로 다시 한번 검증할 필요성이 있다.


그럼에도 복잡한 통계 장치를 추가하지 않고 단순한 burst 규칙과 단계적 탐색만으로 공격과 정상을 완전히 구분했다는 점은 상당히 만족스러운 결과다.
