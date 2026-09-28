# 계층 연결 계약

이 문서는 탐지기 파라미터 튜너 계층 사이에 직접 전달되는 공개 데이터만 정의한다. 데이터셋 경로, 파라미터 목록과 실행 기록은 Orchestration Capsule과 각 계층의 내부 정보로 둔다.

## 공개 계약

| 계약 | 생산자 | 소비자 | 역할 |
|---|---|---|---|
| `NormalizedEvent` | Input | Detector Core | 라벨을 제외한 패킷 이벤트를 전달한다. |
| `GroundTruth` | Input | Evaluator | 각 패킷 이벤트의 그룹과 정답 라벨을 전달한다. |
| `DetectorParams` | Orchestration Capsule | Detector Core, Evaluator | 탐지 실행과 평가 결과 기록에 사용할 파라미터 조합을 전달한다. |
| `DetectionResult` | Detector Core | Evaluator | Window별 상태, 점수와 판단 근거를 전달한다. |
| `EvaluationResult` | Evaluator | Feedback | 사용한 `DetectorParams`와 해당 조합의 평가 지표를 전달한다. |
| 통과한 `DetectorParams` | Feedback | Orchestration Capsule | 각 Stage의 상위 후보를 다음 Stage로, 최종 후보를 test 실행으로 전달한다. |

## 계약 흐름

```text
Input
  ├─ NormalizedEvent ───────────→ Detector Core
  └─ GroundTruth ───────────────→ Evaluator

Orchestration Capsule
  └─ DetectorParams ────────────→ Detector Core, Evaluator

Detector Core
  └─ DetectionResult ───────────→ Evaluator

Evaluator
  └─ EvaluationResult ──────────→ Feedback

Feedback
  └─ passed DetectorParams ─────→ Orchestration Capsule
```

## 스키마

| 계약 | 스키마 |
|---|---|
| `NormalizedEvent` | [`normalized-event.schema.json`](schemas/normalized-event.schema.json) |
| `GroundTruth` | [`ground-truth.schema.json`](schemas/ground-truth.schema.json) |
| `DetectionResult` | [`detection-result.schema.json`](schemas/detection-result.schema.json) |
| `EvaluationResult` | [`evaluation-result.schema.json`](schemas/evaluation-result.schema.json) |

`DetectorParams`는 JSON Schema가 아닌 코드 내부의 작은 불변 구조체로 둔다. Orchestration Capsule이 파라미터 목록의 조합을 만들어 Detector Core에 전달한다.

필드는 다음 일곱 개만 사용한다.

| 필드 | 의미 |
|---|---|
| `window_size` | 한 Window의 시간 길이 |
| `window_stride` | 다음 Window가 시작되는 간격 |
| `deauth_count_threshold` | burst로 인정할 최소 Deauthentication 프레임 수 |
| `burst_gap_seconds` | 같은 burst로 묶을 프레임 사이의 최대 시간 간격 |
| `warning_threshold` | `WARNING`으로 판정할 최소 점수 |
| `attack_threshold` | `ATTACK` 후보로 판정할 최소 점수 |
| `attack_count_threshold` | 최근 1초 안에 최종 `ATTACK` 판정에 필요한 ATTACK 후보 수 |

`EvaluationResult.detector_params`에는 평가에 사용한 일곱 필드를 그대로 기록한다. 따라서 별도의 후보 ID나 설정 해시가 없어도 결과만 보고 어떤 파라미터 조합의 평가인지 확인할 수 있다.
