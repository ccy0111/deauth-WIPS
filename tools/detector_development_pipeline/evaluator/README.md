# Evaluator

Detector가 생성한 BSSID별 `DetectionResult`를 전역 Window 단위로 합치고,
packet 단위 `GroundTruth`와 비교하여 `EvaluationResult`를 만든다.

## 공개 함수

```python
from tools.detector_development_pipeline.evaluator import evaluate

result = evaluate(detections, ground_truth, params)
```

```python
def evaluate(
    detections: Iterable[DetectionResult],
    ground_truth: Iterable[GroundTruth],
    params: DetectorParams,
) -> EvaluationResult:
    ...
```

## 평가 규칙

- `source_id`, `window_start`, `window_end`가 같은 결과를 하나의 Window로 합친다.
- 상태 우선순위는 `ATTACK > WARNING > NORMAL`이다.
- 같은 `source_id`의 GroundTruth 중 `window_start <= event_time <= window_end`를
  만족하는 `Deauth`가 하나라도 있으면 실제 공격 Window다.
- 예측 상태는 `ATTACK`만 양성이다. `WARNING`은 음성으로 평가하되 개수와 비율을
  별도로 기록한다.
- Precision, Recall, F1과 WARNING 비율은 분모가 0이면 `None`이다.
- GroundTruth의 `group_key`는 현재 평가에 사용하지 않는다.

평가 대상은 전달받은 DetectionResult가 구성하는 Window들이다. Detector가 출력하지
않은 빈 Window를 Evaluator가 새로 만들지는 않는다.
