# evaluator

`DetectionResult`와 `GroundTruth`를 결합하는 독립 평가 도구다. Detector를 호출하거나 탐지 설정을 수정하지 않는다. 입력은 `.parquet` 또는 `.jsonl`이며 출력 디렉터리는 비어 있어야 한다.

```bash
python -m tools.pipeline.evaluator \
  --predictions predictions.parquet \
  --ground-truth ground-truth.parquet \
  --policy evaluation-policy.json \
  --dataset-role validation \
  --output artifacts/experiments/<experiment_id>/evaluation
```

정책 파일을 생략하면 `Deauth`와 `ATTACK`을 양성 label로 보고 `WARNING`을 정상으로 매핑한 관점을 대표 지표로 사용한다. 항상 판단 보류 관점과 WARNING의 양쪽 매핑 결과, coverage, event 지표를 함께 기록한다. 구간 GroundTruth는 `minimum_truth_overlap_ratio`로 Window와 정렬한다. `start_time == end_time`인 point GroundTruth는 해당 시각을 포함하는 Window에 매핑하고, 같은 source에서 기본 1초 이내인 양성 point를 하나의 실제 공격 이벤트로 병합한다. 이 간격은 `ground_truth_event_gap_seconds`로 버전 관리한다.

`metrics.json`은 피드백 단계가 직접 읽을 수 있도록 `dataset_role`, Window/Event Precision·Recall·F1, 시간당 오탐과 탐지 지연을 최상위 필드에 기록한다. 상세 관점별 결과는 `details` 아래에 유지한다.

오류 사례에는 DetectionResult 원본 필드를 유지해 원본 Window로 역추적할 수 있다. 완료된 출력 디렉터리는 덮어쓰지 않는다.
